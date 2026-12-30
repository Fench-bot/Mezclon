# Componentes de terceros

El código de Mezclón tiene su propia licencia (ver `LICENSE`). El programa usa además estos componentes, cada uno con la suya:

| Componente | Para qué | Licencia |
|---|---|---|
| [Qt](https://www.qt.io/) y [PySide6](https://pypi.org/project/PySide6-Essentials/) | La interfaz | LGPL v3 |
| [NumPy](https://numpy.org/) y [SciPy](https://scipy.org/) | Análisis y mezcla | BSD de 3 cláusulas |
| [python-sounddevice](https://python-sounddevice.readthedocs.io/) y PortAudio | Salida de audio | MIT |
| [FFmpeg](https://ffmpeg.org/), vía [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | Leer y convertir audio | GPL (binario de FFmpeg), BSD (imageio-ffmpeg) |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Música de YouTube | Unlicense |
| [Pillow](https://python-pillow.org/) | Imágenes | MIT-CMU |
| [segno](https://github.com/heuer/segno) | Códigos QR | BSD de 3 cláusulas |
| Tipografías Anton, DM Sans y Fira Sans | Textos | SIL Open Font License (ver `mezclon/fonts`) |

## Qt y PySide6 (LGPL v3)

Se usan sin modificar y como bibliotecas aparte: en la carpeta del programa (`_internal\PySide6`) están los archivos de Qt, que podés reemplazar por otra versión compatible. Su código fuente está en <https://download.qt.io/official_releases/QtForPython/> y el texto de la licencia en <https://www.gnu.org/licenses/lgpl-3.0.html>.
