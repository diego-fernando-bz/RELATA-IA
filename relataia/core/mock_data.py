from __future__ import annotations

from .models import Project, Scene, new_id


def mock_scenes(project: Project) -> list[Scene]:
    """Genera escenas de ejemplo para probar el recorrido sin APIs reales."""
    idea = project.idea.strip() or "una historia misteriosa"
    style = project.style
    scenes = [
        Scene(
            id=new_id("scene"),
            order=1,
            title="Gancho",
            narration=(
                f"¿Qué pasaría si descubrieras que {idea} esconde una clave "
                "que nadie esperaba?"
            ),
            image_prompt=(
                f"Plano cinematográfico vertical, iluminación dramática, "
                f"estilo {style}, atmósfera misteriosa, sin texto."
            ),
            duration_seconds=4.0,
            subtitles="¿Qué pasaría si descubrieras una clave oculta?",
            transition="Fundido",
        ),
        Scene(
            id=new_id("scene"),
            order=2,
            title="Contexto",
            narration=(
                "Todo comenzó con un detalle pequeño: una fecha, una sombra "
                "y una pregunta sin respuesta."
            ),
            image_prompt=(
                f"Documental animado, mapa antiguo, reloj, luz azul, "
                f"estilo {style}, composición vertical, sin texto."
            ),
            duration_seconds=5.0,
            subtitles="Un detalle pequeño cambió todo.",
            transition="Deslizar",
        ),
        Scene(
            id=new_id("scene"),
            order=3,
            title="Conflicto",
            narration=(
                "La primera explicación parecía simple, pero cada respuesta "
                "abría una nueva pregunta."
            ),
            image_prompt=(
                f"Tensión narrativa, siluetas, niebla, contraste alto, "
                f"estilo {style}, encuadre cercano, sin texto."
            ),
            duration_seconds=5.0,
            subtitles="Cada respuesta abría otra pregunta.",
            transition="Zoom",
        ),
        Scene(
            id=new_id("scene"),
            order=4,
            title="Clímax",
            narration=(
                "Y entonces, el detalle olvidado se convirtió en la pieza "
                "final del rompecabezas."
            ),
            image_prompt=(
                f"Revelación dramática, foco sobre un objeto, sombras, "
                f"estilo {style}, luz azul eléctrica, sin texto."
            ),
            duration_seconds=4.5,
            subtitles="El detalle olvidado era la pieza final.",
            transition="Fundido",
        ),
        Scene(
            id=new_id("scene"),
            order=5,
            title="Cierre",
            narration=(
                "La historia no terminó con una respuesta, sino con una forma "
                "nueva de mirar lo que creíamos conocer."
            ),
            image_prompt=(
                f"Cierre reflexivo, horizonte, atmósfera nocturna, "
                f"estilo {style}, composición vertical, sin texto."
            ),
            duration_seconds=4.0,
            subtitles="A veces la respuesta cambia la pregunta.",
            transition="Fundido",
        ),
    ]
    return scenes


def demo_projects() -> list[Project]:
    """Proyectos iniciales simulados para la pantalla de inicio."""
    project_1 = Project(
        id="project_demo_documental",
        name="La ciudad que desapareció",
        idea=(
            "Un documental narrativo sobre una ciudad antigua cubierta por "
            "la selva y redescubierta por accidente."
        ),
        style="Documental cinematográfico",
        duration_seconds=60,
        status="guion",
    )
    project_1.scenes = mock_scenes(project_1)

    project_2 = Project(
        id="project_demo_misterio",
        name="Misterio en la estación",
        idea="Una noche extraña en una estación de tren abandonada.",
        style="Noir animado",
        duration_seconds=45,
        status="borrador",
    )

    project_3 = Project(
        id="project_demo_historia",
        name="Origen de una leyenda",
        idea="Cómo se creó una leyenda local contada por su protagonista.",
        style="Documental cálido",
        duration_seconds=90,
        status="completado",
        output_path="",
    )
    project_3.scenes = mock_scenes(project_3)

    return [project_1, project_2, project_3]
