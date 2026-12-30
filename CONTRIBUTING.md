# Cómo colaborar

Gracias por querer ayudar. Mezclón se puede leer bajo [PolyForm Noncommercial 1.0.0](LICENSE): lo podés leer, usar y modificar para
fines no comerciales, pero no venderlo ni redistribuirlo comercialmente.

- **Errores y sugerencias**: abrí un *issue* con la plantilla correspondiente. Contá el sistema operativo, la versión (Configuración > Avanzado > Acerca de)
  y, si podés, qué canción o link lo provocó.
- **Cambios en el código**: abrí primero un issue para conversarlo. Los *pull requests* se aceptan a criterio del autor.
- Al enviar un pull request aceptás que tu aporte se publique bajo la misma licencia y que el autor pueda usarlo en versiones comerciales del proyecto.
- Si agregás algo visible, sumá una línea al `CHANGELOG.md`.

## Cómo está armado el código

`dj.py` solo arranca el programa; todo lo demás está en la carpeta `mezclon/`:

| Módulo | Qué tiene |
| --- | --- |
| `libs`, `updater` | actualización de librerías y del programa (`libs` corre antes de importar numpy) |
| `analysis`, `mixing`, `engine` | análisis de cada tema, elección de la mezcla y motor de audio |
| `core`, `entry`, `remote` | el DJ (cola, elección del próximo, invitados), los temas y el control remoto |
| `guests` | servidor y páginas del celular |
| `i18n`, `en` | idiomas: el texto original está en español, `tr("…")` lo traduce con el diccionario de `en.py` (programa y páginas del celular). Al agregar un texto nuevo hay que agregarlo a `en.py`; `tests/test_i18n.py` lo comprueba |
| `net` | uso de internet: modo de ahorro automático, velocidad medida, tiempos y reintentos de yt-dlp (las bajadas de `core` pasan por su fila) |
| `portable`, `library` | modo portátil (carpeta «datos» junto al programa), carpeta de música por géneros y exportación a pendrive |
| `wrapped` | resumen de la sesión (datos) |
| `posters` | tarjetas del resumen: pósters 9:16 dibujados con Pillow (tipografías en `mezclon/fonts`) |
| `qt/`, `theme`, `iconos` | interfaz (PySide6): `ventana` es la ventana principal, `pag_*` las pantallas, `cfg_*` la configuración y `dlg_*` los diálogos |
| `legal` | autoría, chequeo de LICENSE y verificación de la copia oficial |

Antes de enviar un cambio: `python tests/run_all.py` (autoprueba y pruebas; no necesitan placa de sonido ni internet). Las de la interfaz corren sin pantalla (`QT_QPA_PLATFORM=offscreen`).

