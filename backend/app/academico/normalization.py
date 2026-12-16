from datetime import time


DIAS_BANNER = {
    "M": 1,
    "T": 2,
    "W": 3,
    "R": 4,
    "F": 5,
    "S": 6,
    "U": 7,
}


def normalizar_dias(valor: str | None) -> list[int]:
    if valor is None or not valor.strip():
        return []
    dias: list[int] = []
    for codigo in valor.strip().upper():
        if codigo not in DIAS_BANNER:
            raise ValueError(f"Código de día no reconocido: {codigo}")
        dia = DIAS_BANNER[codigo]
        if dia not in dias:
            dias.append(dia)
    return dias


def normalizar_hora(valor: int | str | time | None) -> time | None:
    if valor is None:
        return None
    if isinstance(valor, time):
        return valor
    if isinstance(valor, str):
        limpio = valor.strip()
        if not limpio:
            return None
        if ":" in limpio:
            partes = limpio.split(":")
            if len(partes) != 2 or not all(parte.isdigit() for parte in partes):
                raise ValueError(f"Hora no reconocida: {valor}")
            hora, minuto = map(int, partes)
        elif limpio.isdigit():
            valor = int(limpio)
        else:
            raise ValueError(f"Hora no reconocida: {valor}")
    if isinstance(valor, int):
        if valor in {0, 1}:
            return None
        hora, minuto = divmod(valor, 100)
    if not 0 <= hora <= 23 or not 0 <= minuto <= 59:
        raise ValueError(f"Hora fuera de rango: {valor}")
    return time(hora, minuto)
