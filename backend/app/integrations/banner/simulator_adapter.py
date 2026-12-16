from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock
from time import monotonic
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from app.integrations.banner.circuit import CircuitBreaker
from app.integrations.banner.dto import (
    AcademicContext,
    Course,
    Dataset,
    Eligibility,
    RegistrationAttempt,
    ResetResult,
    ScenarioResult,
    Section,
    Term,
)
from app.integrations.banner.errors import (
    BannerConflict,
    BannerInvalidResponse,
    BannerNotFound,
    BannerUnavailable,
)
from app.integrations.banner.gateway import GatewayResult


T = TypeVar("T")


@dataclass
class _CacheEntry:
    payload: Any
    stored_at_monotonic: float
    verified_at: datetime


class BannerSimulatorAdapter:
    """Adaptador HTTP; ninguna regla de dominio depende de rutas del simulador."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        admin_key: str,
        timeout_ms: int,
        max_get_retries: int,
        cache_ttl_seconds: int,
        stale_fallback_seconds: int,
        circuit_failure_threshold: int,
        circuit_open_seconds: int,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._admin_key = admin_key
        self._max_get_retries = max(0, max_get_retries)
        self._cache_ttl = max(0, cache_ttl_seconds)
        self._stale_fallback = max(self._cache_ttl, stale_fallback_seconds)
        self._cache: dict[str, _CacheEntry] = {}
        self._cache_lock = Lock()
        self._circuit = CircuitBreaker(
            threshold=circuit_failure_threshold,
            open_seconds=circuit_open_seconds,
        )
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=max(0.001, timeout_ms / 1000),
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    @staticmethod
    def _verified_at(payload: Any) -> datetime:
        if isinstance(payload, dict):
            meta = payload.get("meta")
            if isinstance(meta, dict) and meta.get("lastVerifiedAt"):
                return datetime.fromisoformat(
                    str(meta["lastVerifiedAt"]).replace("Z", "+00:00")
                )
        return datetime.now(timezone.utc)

    @staticmethod
    def _cache_key(path: str, params: dict[str, Any] | None) -> str:
        if not params:
            return path
        encoded = "&".join(
            f"{key}={params[key]}" for key in sorted(params) if params[key] is not None
        )
        return f"{path}?{encoded}"

    def _cached(self, key: str, *, maximum_age: int) -> _CacheEntry | None:
        with self._cache_lock:
            entry = self._cache.get(key)
        if entry is None:
            return None
        age = monotonic() - entry.stored_at_monotonic
        return entry if age <= maximum_age else None

    def _store(self, key: str, payload: Any) -> _CacheEntry:
        entry = _CacheEntry(
            payload=payload,
            stored_at_monotonic=monotonic(),
            verified_at=self._verified_at(payload),
        )
        with self._cache_lock:
            self._cache[key] = entry
        return entry

    @staticmethod
    def _detail(response: httpx.Response) -> object:
        try:
            payload = response.json()
        except ValueError:
            return response.text[:500]
        return payload.get("detail", payload) if isinstance(payload, dict) else payload

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.status_code < 400:
            return
        detail = self._detail(response)
        if response.status_code == 404:
            raise BannerNotFound(str(detail))
        if response.status_code in {409, 422}:
            raise BannerConflict(str(detail), detail=detail)
        if response.status_code >= 500:
            raise BannerUnavailable(f"Simulador no disponible ({response.status_code})")
        raise BannerInvalidResponse(
            f"El simulador rechazó la solicitud ({response.status_code}): {detail}"
        )

    def _get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        force_refresh: bool,
        allow_stale: bool,
    ) -> GatewayResult[Any]:
        key = self._cache_key(path, params)
        if not force_refresh:
            fresh = self._cached(key, maximum_age=self._cache_ttl)
            if fresh is not None:
                return GatewayResult(fresh.payload, fresh.verified_at)

        if self._circuit.is_open():
            stale = self._cached(key, maximum_age=self._stale_fallback)
            if allow_stale and stale is not None:
                return GatewayResult(stale.payload, stale.verified_at, stale=True)
            raise BannerUnavailable("Circuito del simulador temporalmente abierto")

        last_error: Exception | None = None
        for _attempt in range(self._max_get_retries + 1):
            try:
                response = self._client.get(
                    path,
                    params=params,
                    headers={"X-API-Key": self._api_key},
                )
                self._raise_for_status(response)
                payload = response.json()
                entry = self._store(key, payload)
                self._circuit.success()
                return GatewayResult(payload, entry.verified_at)
            except (httpx.RequestError, BannerUnavailable, ValueError) as error:
                last_error = error

        self._circuit.failure()
        stale = self._cached(key, maximum_age=self._stale_fallback)
        if allow_stale and stale is not None:
            return GatewayResult(stale.payload, stale.verified_at, stale=True)
        raise BannerUnavailable("No se pudo consultar el simulador") from last_error

    def _post_json(
        self,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        admin: bool = False,
        idempotency_key: str | None = None,
    ) -> Any:
        if self._circuit.is_open():
            raise BannerUnavailable("Circuito del simulador temporalmente abierto")
        headers = {
            "X-Admin-Key" if admin else "X-API-Key": (
                self._admin_key if admin else self._api_key
            )
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            response = self._client.post(path, json=payload, headers=headers)
            self._raise_for_status(response)
            value = response.json()
        except (httpx.RequestError, BannerUnavailable, ValueError) as error:
            self._circuit.failure()
            if isinstance(error, BannerUnavailable):
                raise
            raise BannerUnavailable("No se pudo actualizar el simulador") from error
        self._circuit.success()
        with self._cache_lock:
            self._cache.clear()
        return value

    @staticmethod
    def _parse(model: type[T] | Any, payload: Any) -> T:
        try:
            if isinstance(model, type) and issubclass(model, BaseModel):
                return model.model_validate(payload)
            return TypeAdapter(model).validate_python(payload)
        except ValidationError as error:
            raise BannerInvalidResponse("Contrato inválido del simulador") from error

    def _parsed_get(
        self,
        model: type[T] | Any,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        force_refresh: bool = False,
        allow_stale: bool = True,
    ) -> GatewayResult[T]:
        result = self._get_json(
            path,
            params=params,
            force_refresh=force_refresh,
            allow_stale=allow_stale,
        )
        return GatewayResult(
            value=self._parse(model, result.value),
            verified_at=result.verified_at,
            stale=result.stale,
        )

    def current_dataset(self, *, force_refresh: bool = False) -> GatewayResult[Dataset]:
        return self._parsed_get(
            Dataset,
            "/api/v1/datasets/current",
            force_refresh=force_refresh,
        )

    def list_terms(self, *, force_refresh: bool = False) -> GatewayResult[list[Term]]:
        return self._parsed_get(
            list[Term],
            "/api/v1/terms",
            force_refresh=force_refresh,
        )

    def list_courses(
        self,
        term_id: str,
        *,
        force_refresh: bool = False,
    ) -> GatewayResult[list[Course]]:
        return self._parsed_get(
            list[Course],
            f"/api/v1/terms/{term_id}/courses",
            force_refresh=force_refresh,
        )

    def list_sections(
        self,
        term_id: str,
        *,
        course_code: str | None = None,
        force_refresh: bool = False,
        allow_stale: bool = True,
    ) -> GatewayResult[list[Section]]:
        return self._parsed_get(
            list[Section],
            f"/api/v1/terms/{term_id}/sections",
            params={"courseCode": course_code} if course_code else None,
            force_refresh=force_refresh,
            allow_stale=allow_stale,
        )

    def get_section(
        self,
        nrc: str,
        *,
        force_refresh: bool = False,
        allow_stale: bool = True,
    ) -> GatewayResult[Section]:
        return self._parsed_get(
            Section,
            f"/api/v1/sections/{nrc}",
            force_refresh=force_refresh,
            allow_stale=allow_stale,
        )

    def academic_context(
        self,
        student_id: str,
        term_id: str,
        *,
        force_refresh: bool = False,
        allow_stale: bool = True,
    ) -> GatewayResult[AcademicContext]:
        return self._parsed_get(
            AcademicContext,
            f"/api/v1/students/{student_id}/academic-context",
            params={"termId": term_id},
            force_refresh=force_refresh,
            allow_stale=allow_stale,
        )

    def validate_eligibility(
        self,
        *,
        simulation_id: str,
        student_id: str,
        term_id: str,
        nrcs: list[str],
        demo_run_id: str | None,
    ) -> Eligibility:
        payload = self._post_json(
            "/api/v1/eligibility/validate",
            payload={
                "simulation_id": simulation_id,
                "student_id": student_id,
                "term_id": term_id,
                "nrcs": nrcs,
                "demo_run_id": demo_run_id,
            },
        )
        return self._parse(Eligibility, payload)

    def simulate_registration(
        self,
        *,
        simulation_id: str,
        student_id: str,
        term_id: str,
        nrcs: list[str],
        demo_run_id: str,
        idempotency_key: str,
    ) -> RegistrationAttempt:
        payload = self._post_json(
            "/api/v1/registration/attempts",
            payload={
                "simulation_id": simulation_id,
                "student_id": student_id,
                "term_id": term_id,
                "nrcs": nrcs,
                "demo_run_id": demo_run_id,
            },
            idempotency_key=idempotency_key,
        )
        return self._parse(RegistrationAttempt, payload)

    def advance_scenario(
        self,
        *,
        simulation_id: str,
        student_id: str,
        demo_run_id: str,
        transition: str,
        idempotency_key: str,
    ) -> ScenarioResult:
        payload = self._post_json(
            f"/internal/v1/demo-runs/{demo_run_id}/advance",
            payload={
                "simulation_id": simulation_id,
                "student_id": student_id,
                "transition": transition,
            },
            admin=True,
            idempotency_key=idempotency_key,
        )
        return self._parse(ScenarioResult, payload)

    def reset_demo_runs(self, run_ids: list[str]) -> ResetResult:
        payload = self._post_json(
            "/internal/v1/demo-runs/reset",
            payload={"run_ids": run_ids},
            admin=True,
        )
        return self._parse(ResetResult, payload)

    def reset_all(self) -> ResetResult:
        payload = self._post_json("/internal/v1/reset", admin=True)
        return self._parse(ResetResult, payload)
