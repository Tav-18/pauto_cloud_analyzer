# Power Automate Review

App Django para revisar buenas prácticas de Power Automate Cloud y Power Automate Desktop mediante análisis asistido por IA.

## Estructura

- services/cloud: lógica para revisión de Power Automate Cloud.
- services/desktop: lógica para revisión de Power Automate Desktop.
- services/common: normalización y utilidades compartidas.
- services/exporters: generación de reportes Excel.
- templates: pantallas HTML de la herramienta.
- static: estilos, scripts e imágenes.
- skills: respaldo/documentación de Skills utilizadas.

## Integración en Django

Agregar en INSTALLED_APPS:

apps.power_automate_review.apps.PowerAutomateReviewConfig

Agregar en urls.py principal:

path("", include("apps.power_automate_review.urls"))

## Variables requeridas

Revisar el archivo .env.example.

## Custom Skills

La app no incluye una carpeta local de prompts o skills porque actualmente el análisis se ejecuta mediante Custom Skills registradas en Anthropic.

El proyecto consume las Skills mediante variables de entorno:

- ANTHROPIC_SKILL_ID
- ANTHROPIC_SKILL_VERSION
- ANTHROPIC_DESKTOP_SKILL_ID
- ANTHROPIC_DESKTOP_SKILL_VERSION