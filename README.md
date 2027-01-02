<p align="center">
  <img src="assets/banner.png" alt="Mezclón, el DJ que mezcla solo" width="100%">
</p>

# Mezclón

**El DJ que mezcla solo.** Le pasás carpetas, archivos o links de YouTube y va armando el set: mide el tempo de cada tema, elige cuál sigue, ecualiza y hace la transición como lo haría alguien en una mesa, con los dos temas sonando juntos y los graves cambiando justo en el cambio de frase. Pensado para dejarlo sonando en una fiesta sin tener que estar encima.

<p align="center"><img src="docs/img/sonando-oscuro.png" alt="Mezclón mezclando dos temas" width="100%"></p>

## Así se ve

Tema oscuro o claro, a elección en Configuración. Las capturas usan listas de ejemplo.

<p align="center">
  <img src="docs/img/inicio-oscuro.png" alt="Inicio" width="49%">
  <img src="docs/img/biblioteca-oscuro.png" alt="Biblioteca de listas" width="49%">
</p>
<p align="center">
  <img src="docs/img/buscar-oscuro.png" alt="Buscar en YouTube" width="49%">
  <img src="docs/img/inicio-claro.png" alt="Inicio en tema claro" width="49%">
</p>
<p align="center">
  <img src="docs/img/biblioteca-claro.png" alt="Biblioteca en tema claro" width="49%">
  <img src="docs/img/sonando-claro.png" alt="Sonando en tema claro" width="49%">
</p>

## Qué lo hace distinto

- **Mezcla como un DJ.** Elige el siguiente tema por tempo, tonalidad y energía, y la técnica de mezcla según el par de temas. Cada género (bachata, cumbia, cuarteto, salsa, baladas, pop, reggaetón, hip hop y trap, rock, electrónica, techengue y uno general) tiene su manera de mezclar.
- **Se autoevalúa.** Antes de cada mezcla a tempo revisa si los golpes de los dos temas calzan y corrige el desfase. Si un par salió mal, la próxima vez lo mezcla suave sin forzar el ritmo.
- **Aprende.** Guarda cómo le fue con cada tipo de caso y con cada técnica, y aprende de lo que salteás: los temas que descartás seguido salen menos.
- **Ordenar por mezcla.** Reacomoda lo que falta de la lista para que cada tema mezcle bien con el anterior. Además podés arrastrar los temas para ordenarlos a mano.
- **Todo en listas.** Armá tus listas, fijalas, ponales portada y compartilas con un código corto que tu amigo pega en su Mezclón.
- **Modo fiesta.** Bloquea botones, lista y volumen, impide que la compu se suspenda y no deja cerrar la ventana por accidente.
- **Pedidos por QR.** Los invitados, en el mismo Wi-Fi, piden temas desde el celular; ningún pedido entra sin que lo apruebes. Con el panel de administrador manejás la fiesta desde el teléfono.
- **Botonera.** Sirena, aplausos, redoble y otros efectos, más tus propios audios, sobre la música que suena.
- **Descubrir.** Te sugiere temas que no tenés a partir de lo que más escuchás; vos elegís cuáles sumar.
- **Grabá tu set.** Guarda la noche entera en un mp3, tal como sonó, con la lista de temas y el minuto en que entra cada uno.
- **Funciona sin internet.** Lo ya bajado suena igual, y hay un modo sin internet que no hace ninguna conexión.
- **Paquete IA opcional.** Un modelo liviano de beats que se baja una vez y mejora el análisis; sin él, el DJ mezcla igual con su análisis propio.

## Cómo instalar

Hace falta Windows 10 (versión 1809 o más nueva) u 11, de 64 bits.

1. En la sección [Releases](../../releases) bajá **`Mezclon-Setup.exe`**.
2. Abrilo. Si Windows muestra «Windows protegió tu PC», tocá **Más información** y después **Ejecutar de todas formas**: el instalador no está firmado digitalmente, por eso aparece el aviso.
3. Seguí el asistente. No hace falta ser administrador.
4. Abrí **Mezclón** desde el menú Inicio. La primera vez muestra un tutorial.

Si ya lo tenías, ejecutá el nuevo instalador encima: conserva tu biblioteca, tus listas y tu configuración. También hay un `Mezclon-win64.zip` portátil (se descomprime y se abre `Mezclon.exe`). `SHA256SUMS.txt` trae las huellas de las descargas; en [SECURITY.md](SECURITY.md) está cómo verificarlas.

**Para compilarlo vos:** clonás el repositorio y hacés doble clic en `build.bat` (instala lo que falte; para el Paquete IA hace falta Python 3.13 o 3.12). Deja el programa en `dist\Mezclon`. Para armar el instalador, `installer\build_installer.bat`. O desde el código:

```
pip install -r requirements.txt
python dj.py
```

## Cómo se usa

Tocá **Agregar música** (archivos, una carpeta, un link de YouTube, una playlist o «Mi música»), elegí a qué lista va, elegí el género o dejalo en automático, y tocá reproducir. Mientras suena podés pausar, pasar al siguiente mezclando, volver al anterior, saltar el próximo o sacar un tema que no te gusta. Los videoclips de YouTube se limpian (intros habladas, escenas y finales sin música) y todos los temas suenan parejos de volumen.

## App móvil

**Mezclón Móvil** es la versión para el celular: sin internet, sin tienda de aplicaciones y con la música que tengas guardada en el teléfono. Abrila desde el navegador, agregala a la pantalla de inicio (en iPhone: Compartir > «Agregar a pantalla de inicio»; en Android: menú > «Instalar app») y mezclá tus listas.

**De la PC al celular.** Clic derecho en una lista > «Pasar al celular»: escaneás un QR (mismo Wi-Fi) y la abrís en Mezclón Móvil con sus canciones. También funciona al revés y de celular a celular.

<p align="center">
  <img src="docs/img/qr-movil.png" alt="QR de Mezclón Móvil" width="160"><br>
  <a href="https://fench-bot.github.io/mezclon-movil/">fench-bot.github.io/mezclon-movil</a> · <a href="https://github.com/Fench-bot/mezclon-movil">ver el proyecto</a>
</p>

## Para tener en cuenta

Funciona mejor con música de ritmo marcado. En temas sin batería o en grabaciones en vivo no hay un beat estable al que agarrarse, y ahí hace una mezcla libre más larga.

**Actualizaciones.** Cada tanto busca si hay un Mezclón más nuevo (y versiones estables de sus librerías) y siempre te pregunta antes de actualizar. Nunca mira betas. Se apaga en Configuración > Actualizaciones. Al volver a abrir, una ventana cuenta las novedades.

**Tus datos** (configuración, listas y descargas temporales) quedan en `~/.mezclon`. Si el programa se cierra por un error, te ofrece mandar el reporte a GitHub solo si vos querés, y sin datos personales.

## Licencia

El código se puede leer, usar y modificar para fines no comerciales, pero no se puede vender ni usar en un negocio sin permiso. No es open source en el sentido estricto: la licencia es [PolyForm Noncommercial 1.0.0](LICENSE). El nombre y el logo tienen sus reglas en [TRADEMARKS.md](TRADEMARKS.md). Si lo querés usar comercialmente, escribime.

El programa no trae música. Bajar contenido de YouTube puede ir contra sus términos o contra las leyes de derechos de autor de tu país, así que usalo con material que tengas derecho a usar. Para tocar en público conviene revisar las licencias de ejecución pública que correspondan.

Está hecho con [Qt / PySide6](https://doc.qt.io/qtforpython-6/), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org/), [SponsorBlock](https://sponsor.ajay.app/), NumPy, SciPy y sounddevice. Los cambios de cada versión están en el [CHANGELOG](CHANGELOG.md); para colaborar o reportar algo, [CONTRIBUTING.md](CONTRIBUTING.md). Usa las tipografías Anton, DM Sans y Fira Sans (SIL Open Font License 1.1, textos en `mezclon/fonts/`). Las licencias de cada componente están en [THIRD_PARTY.md](THIRD_PARTY.md).

© Nzzo
