"""Importa todos los modelos para registrar su metadata en Alembic."""

from app.auth import models as auth_models  # noqa: F401
from app.analitica import models as analitica_models  # noqa: F401
from app.catalogo import models as catalogo_models  # noqa: F401
from app.academico import models as academico_models  # noqa: F401
from app.alternativas import models as alternativas_models  # noqa: F401
from app.delegaciones import models as delegaciones_models  # noqa: F401
from app.demo import models as demo_models  # noqa: F401
from app.notificaciones import models as notificaciones_models  # noqa: F401
from app.solicitudes import models as solicitudes_models  # noqa: F401
