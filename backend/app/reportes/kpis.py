"""KPI de productividad: cumplimiento del plan.

Del plan que la persona mandó ayer, qué parte hizo hoy: "si" vale 1, "parcial" 0,5 y "no" 0.
Los pasos "sin_info" no cuentan. La semana suma los pasos de todos sus días (no promedia porcentajes),
así un día con 6 pasos pesa más que uno con 1.
También se cuentan los problemas que no se le avisaron al cliente.
"""

from dataclasses import dataclass

PUNTOS = {"si": 1.0, "parcial": 0.5, "no": 0.0}


@dataclass(frozen=True)
class Cumplimiento:
    pasos: int  # pasos con información
    puntos: float  # suma de puntos de esos pasos
    problemas_sin_avisar: int

    @property
    def porcentaje(self) -> int | None:
        return round(100 * self.puntos / self.pasos) if self.pasos else None


def del_analisis(resultado: dict) -> Cumplimiento:
    pasos = [p for p in resultado.get("pasos_planificados") or [] if p.get("cumplido") in PUNTOS]
    problemas = resultado.get("problemas") or []
    return Cumplimiento(
        pasos=len(pasos),
        puntos=sum(PUNTOS[p["cumplido"]] for p in pasos),
        problemas_sin_avisar=sum(1 for p in problemas if p.get("cliente_informado") != "si"),
    )


def sumar(dias: list[Cumplimiento]) -> Cumplimiento:
    return Cumplimiento(
        pasos=sum(d.pasos for d in dias),
        puntos=sum(d.puntos for d in dias),
        problemas_sin_avisar=sum(d.problemas_sin_avisar for d in dias),
    )
