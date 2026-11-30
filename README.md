<p align="center">
  <img src="assets/social-preview.png" alt="Mezclón - el DJ que mezcla solo" width="720">
</p>

<p align="center">
  <img alt="Versión" src="https://img.shields.io/badge/versi%C3%B3n-0.10.0-5df0ff">
  <img alt="Plataforma" src="https://img.shields.io/badge/plataforma-Windows%2010%2F11-informational">
  <img alt="Licencia" src="https://img.shields.io/badge/licencia-PolyForm%20Noncommercial-ff6ee0">
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-blue">
</p>

# Mezclón

**Mezclón** es un DJ de escritorio que mezcla tus canciones en tiempo real como lo haría una persona con una mesa: detecta el tempo y los compases,
elige el siguiente tema, ecualiza y hace las transiciones según el género. Pensado para dejarlo sonando en una fiesta sin nadie al control.

![Mesa de DJ](docs/img/mesa.png)

> Capturas de ejemplo con audio sintético; las fuentes pueden variar según el sistema.

## Características

- **Fuentes de música**: archivos de audio y video (mp3, mp4, m4a, wav, flac, ogg...), carpetas completas, links de YouTube y playlists de YouTube.
- **Análisis automático**: BPM, grilla de beats, compases y energía de cada tema; ecualización automática por tema.
- **Mezcla tipo DJ**: mezcla con EQ, cambio de graves, mezcla con filtro, mezcla libre y echo out. Las mezclas son largas (15–30 s)
  y los temas conviven; nunca repite la misma técnica dos veces seguidas ni deja silencios entre temas.
- **Estilo por género**: bachata, rock, electrónica, techengue y general. Se detecta por el nombre de la carpeta o playlist, o se elige a mano.
- **Limpieza de videoclips**: recorta intros habladas, escenas y finales sin música; en YouTube usa además las marcas "no música" de SponsorBlock.
- **Lista inteligente**: detecta y omite canciones repetidas (aunque vengan con otro nombre), nunca mezcla dos iguales y permite eliminar temas.
- **Control en vivo**: pausar y reanudar en el mismo punto, "Mezclar ya", volumen, medidores estéreo por deck.
- **Guardar la música**: baja las canciones de YouTube a una carpeta, solo audio y livianas (MP3 128–256 kbps u original), para importarlas la próxima vez.
- **Configuración integrada**: opciones persistentes y un **ecualizador general** de 5 bandas que actúa sobre todo el sonido.
- **Interfaz adaptable**: se ajusta a cualquier tamaño de ventana; F11 para pantalla completa.

![Ecualizador general](docs/img/ecualizador.png)

## Requisitos

- Windows 10/11 (también funciona desde el código en Linux y macOS).
- Python 3.10 o superior solo si vas a compilar o ejecutar desde el código. `build.bat` lo instala si falta.
- Conexión a Internet para descargar dependencias y para usar links de YouTube.

## Instalación

### Opción A: ejecutable de Windows

1. Descargá o cloná este repositorio.
2. Doble clic en `build.bat`. Crea un entorno virtual, instala las dependencias y compila.
3. El programa queda en `dist\Mezclon\Mezclon.exe` y es autosuficiente (incluye ffmpeg y yt-dlp). Además genera `dist\Mezclon-win64.zip` y `dist\SHA256SUMS.txt` para compartirlo.

O bajá el ejecutable ya compilado desde la sección **Releases** y verificá su huella SHA-256 (ver [SECURITY.md](SECURITY.md)).

### Opción B: desde el código

```bash
pip install -r requirements.txt
python dj.py
```

## Uso rápido

1. **Agregá música**: *Agregar archivos*, *Agregar carpeta* o *Link YouTube / Playlist*.
2. Elegí el **género** (o dejá *Automático*, que lo deduce del nombre de la carpeta o playlist).
3. Tocá **▶ Iniciar**. El DJ elige el orden y mezcla solo.
4. Opcional: **Guardar selección / Guardar todo** para bajar a tu computadora las canciones de YouTube y usarlas después con *Agregar carpeta*.

| Acción | Cómo |
| --- | --- |
| Eliminar canciones | Seleccionar y botón **Eliminar selección**, tecla `Supr` o clic derecho |
| Pausar / reanudar | **⏸ Pausar** (retoma en el mismo punto) |
| Forzar la mezcla | **⏭ Mezclar ya** |
| Pantalla completa | `F11` (salir con `Esc`) |

## Configuración

Se abre dentro de la misma ventana con **⚙ Configuración** y se guarda en `~/.mezclon/config.json`.

- **General**: orden inteligente, repetir lista, efectos de DJ (riser e impacto, apagado por defecto), limpiar videoclips, pantalla completa.
- **Guardado**: carpeta, calidad (Liviana 128 kbps / Equilibrada 192 / Alta 256 / Original), vaciar descargas temporales.
- **Ecualizador general**: 5 bandas (±12 dB) con curva en vivo y preajustes. Se aplica por encima del EQ del DJ y no altera los archivos guardados.

## Cómo funciona

```
Entradas ──► Descarga / decodificación (yt-dlp, ffmpeg)
         ──► Análisis (BPM, beats, compases, energía, tramo "canción", huella de audio)
         ──► Lista y cerebro del DJ (elige el siguiente tema, evita repetidas)
         ──► Motor en tiempo real (2 decks, EQ de 3 bandas con crossover LR4, mezclas, eco)
         ──► EQ general ──► limitador ──► salida de audio (sounddevice)
```

El comportamiento por género se ajusta en los diccionarios `PROFILES` (duración de mezclas, técnicas, rango de BPM, balance espectral)
y `MOVES` (técnicas disponibles) al inicio de `dj.py`.

## Estructura del proyecto

```
dj.py              Programa completo (análisis, motor de audio, lista, interfaz)
build.bat          Compilación a .exe en Windows (PyInstaller) + zip + SHA-256
requirements.txt   Dependencias de Python
assets/            Logo (SVG/PNG/ICO) e imagen para redes
docs/              Capturas y guía para publicar en GitHub
CHANGELOG.md       Historial de versiones
LICENSE            PolyForm Noncommercial 1.0.0
TRADEMARKS.md      Uso del nombre y el logo
SECURITY.md        Descargas oficiales y reporte de vulnerabilidades
CONTRIBUTING.md    Cómo colaborar
```

## Solución de problemas

- **Un link de YouTube deja de funcionar**: YouTube cambia seguido. Volver a ejecutar `build.bat` (o `pip install -U yt-dlp`) actualiza yt-dlp.
- **No suena nada**: revisá el dispositivo de salida predeterminado de Windows.
- **Una mezcla suena fuera de tempo**: pasa con grabaciones en vivo sin beat estable; el DJ usa mezcla libre en esos casos.

## Licencia y uso

El código es **visible pero no es open source** en el sentido de la OSI: se publica bajo
[PolyForm Noncommercial 1.0.0](LICENSE). Podés leerlo, usarlo y modificarlo para fines **no comerciales**; no se puede vender,
ofrecer como servicio ni redistribuir comercialmente sin permiso del autor. El nombre y el logo tienen reglas aparte ([TRADEMARKS.md](TRADEMARKS.md)).
Para usos comerciales (por ejemplo, un bar o un servicio de DJ que lo use como parte de un negocio) escribile al autor.

## Aviso legal

El programa no incluye música. Descargar contenido de YouTube puede estar limitado por sus términos de servicio y por las leyes de derechos de autor
de tu país; usalo solo con material que tengas derecho a usar. Para usos públicos (bares, eventos) revisá las licencias de ejecución pública que correspondan.

## Créditos

[yt-dlp](https://github.com/yt-dlp/yt-dlp) · [FFmpeg](https://ffmpeg.org/) (vía imageio-ffmpeg) · [SponsorBlock](https://sponsor.ajay.app/) ·
NumPy · SciPy · sounddevice · PyInstaller.

## Más información

Historial de cambios en [CHANGELOG.md](CHANGELOG.md) · Cómo colaborar en [CONTRIBUTING.md](CONTRIBUTING.md).
