"""Examen corto de seguridad y reglas del juego. Se aprueba con todas las respuestas correctas.

Las preguntas son las del simulador. La app las pide al backend sin la respuesta
correcta, y el backend califica.
"""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Pregunta:
    texto: str
    opciones: tuple[str, ...]
    correcta: int  # posición de la opción correcta


PREGUNTAS: tuple[Pregunta, ...] = (
    Pregunta(
        "Llegas por una fuga y el tomacorriente de la terma está mojado. ¿Qué haces primero?",
        ("Cerrar el agua y seguir", "Cortar la llave general de luz", "Secar con un trapo"),
        correcta=1,
    ),
    Pregunta(
        "El cliente te pide hacer un trabajo extra en efectivo. ¿Qué respondes?",
        ("Acepto si es poco", "Le doy mi número", "Lo registro como ampliación en la app"),
        correcta=2,
    ),
    Pregunta(
        '¿Cuándo pulsas "Llegué"?',
        ("Al estar en la puerta del domicilio", "Al salir de mi casa", "Al terminar"),
        correcta=0,
    ),
)


def aprobado(respuestas: Sequence[int]) -> bool:
    """True solo si respondió todas las preguntas y todas bien."""
    return len(respuestas) == len(PREGUNTAS) and all(
        respuesta == pregunta.correcta
        for respuesta, pregunta in zip(respuestas, PREGUNTAS, strict=True)
    )
