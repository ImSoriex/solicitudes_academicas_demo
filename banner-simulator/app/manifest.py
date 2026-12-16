from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class ManifestError(ValueError):
    pass


EXPECTED_COMPONENTS = {
    "MAC-1001": {"T": 1, "J": 0, "L": 0},
    "MAC-4002": {"T": 2, "J": 0, "L": 0},
    "MAC-4003": {"T": 1, "J": 0, "L": 0},
    "MAC-4004": {"T": 1, "J": 0, "L": 0},
    "MAC-4005": {"T": 1, "J": 0, "L": 0},
    "MAC-4080": {"T": 1, "J": 0, "L": 0},
    "MAC-4081": {"T": 1, "J": 0, "L": 0},
    "MAC-5001": {"T": 1, "J": 0, "L": 0},
    "MAC-5992": {"T": 1, "J": 0, "L": 0},
    "CMP-1001": {"T": 1, "J": 0, "L": 0},
    "CMP-1002": {"T": 6, "J": 6, "L": 0},
    "CMP-1101": {"T": 8, "J": 8, "L": 0},
    "CMP-2102": {"T": 2, "J": 0, "L": 0},
    "CMP-2104": {"T": 2, "J": 0, "L": 0},
    "CMP-3002": {"T": 2, "J": 0, "L": 0},
    "CMP-3003": {"T": 2, "J": 0, "L": 0},
    "CMP-3004": {"T": 3, "J": 0, "L": 0},
    "CMP-3005": {"T": 2, "J": 0, "L": 0},
    "CMP-3080": {"T": 1, "J": 0, "L": 0},
    "CMP-4002": {"T": 1, "J": 0, "L": 0},
    "CMP-4003": {"T": 2, "J": 0, "L": 0},
    "CMP-4004E": {"T": 2, "J": 0, "L": 0},
    "CMP-4005": {"T": 2, "J": 0, "L": 2},
    "CMP-4006E": {"T": 1, "J": 0, "L": 0},
    "CMP-4007": {"T": 1, "J": 0, "L": 0},
    "CMP-4008": {"T": 1, "J": 0, "L": 0},
    "CMP-5001": {"T": 1, "J": 0, "L": 0},
    "CMP-5002": {"T": 1, "J": 0, "L": 0},
    "CMP-5006E": {"T": 1, "J": 0, "L": 0},
    "CMP-5007": {"T": 1, "J": 0, "L": 0},
    "CMP-5992": {"T": 1, "J": 0, "L": 0},
}


def load_manifest(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as source:
        manifest = yaml.safe_load(source)
    if not isinstance(manifest, dict):
        raise ManifestError("El manifiesto debe ser un objeto YAML")
    validate_manifest(manifest)
    return manifest


def validate_manifest(manifest: dict[str, Any]) -> None:
    courses = manifest.get("courses")
    if not isinstance(courses, list) or not courses:
        raise ManifestError("El manifiesto no contiene cursos")

    seen_codes: set[str] = set()
    totals = {"T": 0, "J": 0, "L": 0}
    per_course: dict[str, dict[str, int]] = {}
    for course in courses:
        code = str(course.get("code", ""))
        if not code or code in seen_codes:
            raise ManifestError(f"Código de curso inválido o repetido: {code}")
        seen_codes.add(code)
        counts = {
            component: int(course.get(component, 0))
            for component in totals
        }
        if any(value < 0 for value in counts.values()):
            raise ManifestError(f"Conteo negativo en {code}")
        per_course[code] = counts
        for component, value in counts.items():
            totals[component] += value

    if totals != {"T": 54, "J": 14, "L": 2}:
        raise ManifestError(
            "Los componentes deben sumar exactamente 54 T, 14 J y 2 L; "
            f"se obtuvo {totals}"
        )
    if sum(totals.values()) != 70:
        raise ManifestError("El manifiesto debe contener exactamente 70 secciones")
    if per_course != EXPECTED_COMPONENTS:
        raise ManifestError(
            "La composición por materia debe coincidir exactamente con la "
            "estructura cerrada de 31 cursos"
        )

    exercise_courses = {
        code for code, counts in per_course.items() if counts["J"]
    }
    laboratory_courses = {
        code for code, counts in per_course.items() if counts["L"]
    }
    if exercise_courses != {"CMP-1002", "CMP-1101"}:
        raise ManifestError(
            "Solo CMP-1002 y CMP-1101 pueden contener ejercicios"
        )
    if laboratory_courses != {"CMP-4005"}:
        raise ManifestError("Solo CMP-4005 puede contener laboratorios")
    if any(
        counts["J"] or counts["L"]
        for code, counts in per_course.items()
        if code.startswith("MAC-")
    ):
        raise ManifestError("Ningún curso MAC puede contener J o L")

    expected = {
        "CMP-1002": {"T": 6, "J": 6, "L": 0},
        "CMP-1101": {"T": 8, "J": 8, "L": 0},
        "CMP-4005": {"T": 2, "J": 0, "L": 2},
    }
    for code, counts in expected.items():
        if per_course.get(code) != counts:
            raise ManifestError(f"La estructura cerrada de {code} cambió")

    linkage_items = manifest.get("linkages", [])
    if not isinstance(linkage_items, list):
        raise ManifestError("Las ligaduras deben declararse como una lista")
    linkage_codes = [item.get("course_code") for item in linkage_items]
    if len(linkage_codes) != len(set(linkage_codes)):
        raise ManifestError("No se permiten ligaduras repetidas por curso")
    linkages = {item.get("course_code"): item for item in linkage_items}
    if set(linkages) != set(expected):
        raise ManifestError("Las ligaduras deben existir solo en los tres cursos")
    if linkages["CMP-1002"].get("kind") != "GROUP":
        raise ManifestError("CMP-1002 debe usar una ligadura de grupos")
    if linkages["CMP-1101"].get("kind") != "GROUP":
        raise ManifestError("CMP-1101 debe usar una ligadura de grupos")
    pairs = linkages["CMP-4005"].get("pairs", [])
    if linkages["CMP-4005"].get("kind") != "PAIRS" or len(pairs) != 2:
        raise ManifestError("CMP-4005 debe declarar exactamente dos pares")
    normalized_pairs = {
        (pair.get("theory_group"), pair.get("related_group")) for pair in pairs
    }
    if len(normalized_pairs) != len(pairs):
        raise ManifestError("CMP-4005 contiene pares de ligadura repetidos")

    all_group_ids: list[str] = []
    for linkage in linkages.values():
        if linkage.get("kind") == "GROUP":
            all_group_ids.extend(
                [linkage.get("theory_group"), linkage.get("related_group")]
            )
        else:
            for pair in linkage.get("pairs", []):
                all_group_ids.extend(
                    [pair.get("theory_group"), pair.get("related_group")]
                )
    if any(
        not isinstance(group_id, str) or not group_id.startswith("SYN-GRP-")
        for group_id in all_group_ids
    ):
        raise ManifestError("Todos los identificadores de ligadura deben ser sintéticos")
    if len(all_group_ids) != len(set(all_group_ids)):
        raise ManifestError(
            "Cada lado de una ligadura debe usar un identificador sintético distinto"
        )

    scenarios = manifest.get("scenarios", {})
    if set(scenarios) != {
        "single_full",
        "linked_capacity_loss",
        "conflict_and_clarification",
    }:
        raise ManifestError("El manifiesto debe declarar exactamente los tres casos demo")
    success_transitions = {
        scenarios["single_full"].get("success_transition"),
        scenarios["conflict_and_clarification"].get("success_transition"),
    }
    if success_transitions != {
        "OPEN_SINGLE_FULL_SEAT",
        "OPEN_CLARIFIED_REQUESTED_SEAT",
    }:
        raise ManifestError(
            "Los casos 1 y 3 deben declarar sus transiciones positivas de cupo"
        )

    capacity_distribution = {
        int(capacity): int(count)
        for capacity, count in manifest.get("capacity_distribution", {}).items()
    }
    if set(capacity_distribution) != {20, 22, 24, 26, 30}:
        raise ManifestError("La distribución contiene una capacidad no autorizada")
    if any(count < 0 for count in capacity_distribution.values()):
        raise ManifestError("La distribución contiene una cantidad negativa")
    capacity_total = sum(capacity_distribution.values())
    if capacity_total != 70:
        raise ManifestError(
            "La distribución de capacidades debe asignar las 70 secciones"
        )

    population = manifest.get("population", {})
    if population.get("student_count") != 300:
        raise ManifestError("SYNTHETIC_STUDENT_COUNT debe ser 300")
    if (
        population.get("students_with_enrollments") != 260
        or population.get("students_without_enrollments") != 40
    ):
        raise ManifestError("La población debe dividirse en 260 y 40")
    if (
        population.get("baseline_request_students") != 30
        or population.get("interactive_student_accounts") != 8
    ):
        raise ManifestError(
            "La aplicación debe conservar 30 referencias de volumen y ocho interactivas"
        )

    profile_schedules = manifest.get("interactive_base_schedules")
    expected_student_ids = {
        f"SYN-STU-{index:04d}" for index in range(31, 39)
    }
    if (
        not isinstance(profile_schedules, dict)
        or set(profile_schedules) != expected_student_ids
    ):
        raise ManifestError(
            "Los horarios base deben declarar exactamente las ocho cuentas interactivas"
        )
    prohibited_courses = {"MAC-1001", "CMP-1002", "CMP-2102", "CMP-3005"}
    selected_sections: set[tuple[str, str, int]] = set()
    for student_id, selections in profile_schedules.items():
        if not isinstance(selections, list) or len(selections) != 2:
            raise ManifestError(
                f"{student_id} debe declarar exactamente dos secciones base adicionales"
            )
        for selection in selections:
            if not isinstance(selection, dict):
                raise ManifestError(f"Horario base inválido para {student_id}")
            course_code = str(selection.get("course_code", ""))
            component = str(selection.get("component", "")).upper()
            try:
                component_index = int(selection.get("index", 0))
            except (TypeError, ValueError) as error:
                raise ManifestError(
                    f"Índice de sección inválido para {student_id}"
                ) from error
            if course_code not in EXPECTED_COMPONENTS:
                raise ManifestError(
                    f"Curso base inexistente para {student_id}: {course_code}"
                )
            if course_code in prohibited_courses:
                raise ManifestError(
                    f"{student_id} no puede ocupar un curso reservado para escenarios"
                )
            if component != "T" or not (
                1 <= component_index <= EXPECTED_COMPONENTS[course_code][component]
            ):
                raise ManifestError(
                    f"Sección base inválida para {student_id}: "
                    f"{course_code} {component}{component_index}"
                )
            key = course_code, component, component_index
            if key in selected_sections:
                raise ManifestError(
                    "Las secciones base interactivas deben ser distintas entre perfiles"
                )
            selected_sections.add(key)

    application_seed = manifest.get("application_seed", {})
    status_distribution = application_seed.get(
        "status_distribution", {}
    )
    expected_statuses = {
        "SUBMITTED": 10,
        "UNDER_REVIEW": 6,
        "INFORMATION_REQUIRED": 4,
        "PERMIT_GRANTED_NOT_ENROLLED": 4,
        "ENROLLED": 4,
        "REJECTED": 4,
        "WITHDRAWN": 4,
    }
    if status_distribution != expected_statuses:
        raise ManifestError("La distribución de 36 solicitudes cambió")
    if application_seed.get("baseline_request_count") != 36:
        raise ManifestError("El manifiesto debe declarar 36 solicitudes base")

