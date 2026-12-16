from pydantic import BaseModel, ConfigDict, EmailStr


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    nombre: str
    email: EmailStr
    es_estudiante: bool
    es_coordinador: bool
    es_colaborador: bool
    puede_acceder_coordinacion: bool
    permisos_globales: list[str]
    puede_ver_dashboard_global: bool
    puede_exportar_analitica: bool
    puede_exportar_auditoria: bool
    puede_ver_identidades: bool


class UsuarioResumen(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    email: EmailStr


class EstudianteResumen(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    usuario_id: int | None
    codigo_demo: str
    banner_student_id: str
    nombre_demo: str
    es_interactivo: bool
    usuario: UsuarioResumen | None
