class BannerError(RuntimeError):
    """Error base del proveedor académico."""


class BannerUnavailable(BannerError):
    """El proveedor no respondió o su circuito está abierto."""


class BannerNotFound(BannerError):
    """El proveedor no encontró la entidad solicitada."""


class BannerConflict(BannerError):
    def __init__(self, message: str, *, detail: object | None = None) -> None:
        super().__init__(message)
        self.detail = detail


class BannerInvalidResponse(BannerError):
    """El proveedor respondió con un contrato inválido."""


class BannerCapabilityUnavailable(BannerError):
    """La capacidad solicitada no existe para la configuración activa."""
