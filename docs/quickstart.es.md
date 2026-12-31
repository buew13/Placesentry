# PlaceSentry — Español

PlaceSentry es una herramienta local de solo lectura para detectar posibles
problemas en escenarios de Roblox antes de probarlos: piezas superpuestas,
pasos obstruidos, botones pequeños, avisos de interacción y demasiadas piezas.

## Inicio rápido

Necesitas Python 3.10 o posterior. Descarga o clona el repositorio:

```sh
git clone https://github.com/buew13/Placesentry.git
cd Placesentry
python placesentry.py examples/demo.rbxlx --config examples/config.json --lang es
```

Para analizar tu juego, guarda una copia XML desde Roblox Studio (.rbxlx o
.rbxmx). Cambia la ruta al archivo. Puedes abrir el informe HTML en un navegador:

```sh
python placesentry.py taller.rbxlx --lang es --html > informe.html
```

Para archivos binarios (.rbxl/.rbxm), indica un ejecutable local compatible de
Lune con `--lune`. Consulta la [configuración](configuration.md) para conocer
los límites y las reglas.

## Interpretación

Los resultados son indicios estáticos que requieren revisión; no son errores
de juego confirmados ni mediciones de FPS. Usa las rutas de instancias para
localizar y comprobar los objetos en Studio.

`--lang es` localiza el informe de texto y HTML. El esquema JSON, identificadores
de reglas, claves de evidencia y rutas permanecen sin cambios para la
automatización. Las ayudas y los errores de CLI siguen en inglés.

[English README](../README.md) · [Türkçe](quickstart.tr.md) · [Deutsch](quickstart.de.md)
