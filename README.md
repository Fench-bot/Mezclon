<p align="center">
  <img src="assets/banner.png" alt="Mezclón, el DJ que mezcla solo" width="100%">
</p>

# Mezclón

> **📱 Mezclón Móvil (prueba)** — la versión para el celular, sin internet y sin instalar nada de una tienda.
> Abrila desde el teléfono, agregala a la pantalla de inicio y mezclá la música que tengas guardada:
> **<https://fench-bot.github.io/mezclon-movil/>** · [Ver el proyecto](https://github.com/Fench-bot/mezclon-movil)
>
> <img src="docs/img/qr-movil.png" alt="QR de Mezclón Móvil" width="130">

Un DJ para la compu que mezcla solo. Le pasás carpetas, archivos o links de YouTube y va armando el set: busca el tempo de cada tema, elige cuál sigue, ecualiza y hace la transición como lo haría alguien en una mesa, con los dos temas sonando juntos un buen rato y los graves cambiando justo en el cambio de frase.

Lo hice para dejarlo sonando en una fiesta sin tener que estar encima.

![Mesa de DJ](docs/img/mesa.png)

<p align="center"><img src="docs/img/mesa-claro.png" alt="Tema claro" width="49%"> <img src="docs/img/celular.png" alt="Panel del celular de administrador" width="49%"></p>

## Cómo se usa

Agregás música (archivos mp3 o mp4, una carpeta entera, un link de YouTube o una playlist), elegís el género o lo dejás en automático, que lo deduce del nombre de la carpeta, y tocás Iniciar. Cada género tiene su manera de mezclar: bachata, cumbia, cuarteto, salsa, baladas, pop, reggaetón, hip hop y trap, rock, electrónica y techengue, más uno general para todo lo demás. En los más tranquilos (bachata, cumbia, salsa y baladas) además prefiere seguir con canciones cuya tonalidad combine, y en los demás no se fija en eso.

Mientras suena podés pausar y retomar en el mismo punto, forzar la mezcla con "Mezclar ya" o sacar un tema que no te gusta (botón, tecla Supr o clic derecho). Si importás varias carpetas o playlists y una canción se repite, la salta y te avisa; tampoco mezcla un tema con él mismo.

Los videoclips de YouTube los limpia: recorta intros habladas, escenas y finales sin música. Y lo que bajás de YouTube se puede guardar en una carpeta, solo audio y liviano (128 kbps por defecto), para cargarla la próxima vez sin andar buscando los links otra vez.

Todas las canciones suenan parejas: Mezclón mide cuánto "pega" cada una y la sube o baja para que no haya saltos de volumen entre un tema y el siguiente. Se puede apagar en Configuración.

Para una fiesta está el **Modo fiesta**: bloquea los botones, la lista y el volumen para que nadie pause o cambie algo sin querer, impide que la compu se suspenda y no deja cerrar la ventana por accidente. Para salir hay que mantener apretado el mismo botón 3 segundos. Y con **Grabar** (o automáticamente al apretar Iniciar, si lo activás en Configuración) guarda el set entero en un mp3, con la mezcla tal como sonó, y una lista de los temas con el minuto en que entra cada uno.

**Cada fiesta distinta.** Con la mezcla inteligente, el tema inicial se sortea (sin repetir los de las últimas sesiones) y cada tema siguiente se elige al azar entre los que mejor mezclan por tempo, tono y energía, nunca uno que choque. Con la mezcla inteligente apagada se respeta el orden de la lista.

**Con poca señal.** Si el wifi es malo o el internet viene por antena, Mezclón mide la conexión y baja versiones livianas de las canciones, de a una y con reintentos; lo que ya está bajado suena igual sin internet, y los invitados pueden seguir pidiendo temas (Configuración > Guardado e internet).

**Tu música, a donde vayas.** La primera vez Mezclón arma una carpeta «Música Mezclón» con una subcarpeta por género; ponés ahí tus canciones y tocás «Mi música». Desde Configuración > Mi música podés exportar el programa completo (modo portátil, sin instalar nada) y/o la carpeta de música a un pendrive, para tocar en la compu de un amigo. Y desde el panel del celular podés agregar temas y playlists a la lista, eligiendo el género.

![Mi música y pendrive](docs/img/musica.png)

**Motor 2.** El DJ se rehízo: mide el ritmo aunque el tempo se mueva (bandas en vivo, cumbia, rock), mira dónde hay voz en cada tema y sale por el compás donde no se pisan dos voces, y elige la técnica de mezcla según el par de temas. En Configuración hay un «Paquete IA» opcional (modelo liviano de beats, se baja una vez, funciona sin internet y usa la placa de video si hay una compatible; sin él, el DJ mezcla igual con su análisis propio). Configuración ahora se recorre con la rueda del mouse.

**Mezclón al micrófono (0.21).** Vista previa de la próxima mezcla por auriculares, indicador de motor (IA o clásico) en la pantalla principal, diagnóstico exportable e instalador para Windows (`installer/`).

**Sin internet, sin drama.** Con el modo sin internet (botón abajo en la ventana) Mezclón no hace ninguna conexión: suena lo ya bajado y los invitados piden temas de la lista por la red local. El celular del administrador muestra el QR de invitados, el programa te pregunta cuál eliminar cuando hay canciones repetidas, podés saltar de género en plena fiesta y el volumen entre temas es más parejo (con tres niveles a elegir).

**Playlists de YouTube.** Si una playlist no se deja leer, Mezclón te dice por qué (privada, YouTube pide verificar que no sos un robot, borrada, sin internet) y qué hacer: ponerla «No listada», elegir tu navegador en Configuración > Guardado e internet > «Sesión de YouTube», o pegar varios links juntos en «Link YouTube / Playlist» (uno por línea). Las mezclas («Mix») también se pueden agregar.

**Resumen de la noche.** Al apretar Detener, Mezclón te muestra tarjetas con cómo fue la sesión (cuánto sonó, géneros, pedidos de invitados, mezclas) y las guarda como imagen para compartir. Está en español e inglés (Configuración > General), y el nombre al pedir un tema se puede dejar como opcional.

![Resumen de la sesión](docs/img/resumen.png)

**Mezclón en tu bolsillo.** El panel de administrador del celular (el link que está junto al QR) maneja la fiesta: pausa, volumen, «Mezclar ya», «Saltar el próximo», pausa de emergencia, género, abrir o cerrar pedidos, un mensaje para los invitados y la lista de lo que viene, que se puede reordenar. Funciona también con el Modo fiesta puesto. Los invitados ponen su nombre y ven en vivo cómo va su pedido. En la notebook, la lista tiene buscador, orden por columna, favoritos ★ (salen antes, como los pedidos), clic derecho, doble clic para arrancar desde un tema, arrastrar archivos y carpetas, atajos de teclado (F1) y tema claro. «Mis números» cuenta los minutos de música que sonaron en total y los guarda entre sesiones.

**Pedidos de invitados (beta).** Al apretar Iniciar, Mezclón puede mostrar un QR para que los invitados, conectados al mismo Wi-Fi, pidan temas desde el celular: escriben el nombre o pegan un link de YouTube y eligen cuál es. Solo les aparecen versiones originales (de preferencia en audio, sin videoclips, en vivo ni remixes) y con una duración razonable para el género. La página les recomienda pedir temas del género que está sonando, y a vos te muestra de qué género es cada pedido (y te marca los que no coinciden). Cada pedido nuevo te avisa: en la notebook sin sonido (parpadea la barra de tareas y el botón Invitados, la música nunca se corta), en el panel del celular de administrador y, si lo activás, con una notificación de la app ntfy. Los temas pedidos (y tus favoritos) tienen una ventaja (25 % por defecto, se cambia en Configuración) para salir como próximo, pero solo si se mezclan bien con el que suena y son del género de la fiesta. Ningún pedido entra solo: lo aprobás vos en la notebook o desde un link de administrador que se ve junto al QR. Con la tapa de la notebook cerrada sigue sonando, para dejarla guardada lejos de golpes y líquidos. Spotify no está soportado. Se activa en la pantalla «Invitados» y se ajusta en Configuración.

En Configuración está el ecualizador general, de cinco bandas, que se aplica sobre todo lo que suena. Lo demás que ahí cambies se acuerda entre sesiones.

![Ecualizador general](docs/img/ecualizador.png)

## Instalación

En Windows lo más simple es bajar `Mezclon-win64.zip` de la sección Releases, descomprimirlo y abrir `Mezclon.exe`. No hay que instalar nada más. Si querés comprobar la descarga, `SHA256SUMS.txt` trae su huella y en [SECURITY.md](SECURITY.md) está cómo verificarla. Como el ejecutable no está firmado, Windows puede mostrar una advertencia la primera vez.

Para compilarlo vos, clonás el repositorio y hacés doble clic en `build.bat`. Instala lo que falte (Python incluido) y deja el programa en `dist\Mezclon`. Tarda unos minutos.

Si preferís correrlo desde el código:

```
pip install -r requirements.txt
python dj.py
```

## Para tener en cuenta

Funciona mejor con música de ritmo marcado. En temas sin batería o en grabaciones en vivo no hay un beat estable al que agarrarse, y en esos casos hace una mezcla libre más larga.

Se actualiza solo, pero siempre te pregunta. Cada vez que lo abrís, en unos 5 segundos mira dos cosas a la vez: si alguna de sus librerías (yt-dlp, NumPy, SciPy, sounddevice, imageio-ffmpeg) tiene una versión estable nueva, y si en Releases hay un Mezclón más nuevo. Si encuentra algo, aparece un cartel con "¿Actualizar ahora?"; al aceptar se abre una ventana «Actualizando programa» con una barra de avance, se baja lo nuevo, se verifica y el programa se reinicia. Al volver a abrir, una ventana te cuenta las novedades de la versión. Las librerías se prueban antes de usarlas: si no pasan la prueba, se queda con las que ya andaban. Nunca mira betas ni pre-lanzamientos. Se apaga en Configuración, en Actualizaciones, y desde ahí también se busca a mano.

En GitHub solo se publica lo que se le agrega al programa; las versiones de las librerías las baja cada compu por su cuenta.

Los datos del programa (configuración y descargas temporales) quedan en `~/.mezclon`. F11 pasa a pantalla completa.

## Licencia

El código se puede leer, usar y modificar para fines no comerciales, pero no se puede vender ni usar en un negocio sin permiso. No es open source en el sentido estricto; la licencia es [PolyForm Noncommercial 1.0.0](LICENSE). El nombre y el logo tienen sus propias reglas en [TRADEMARKS.md](TRADEMARKS.md). Si lo querés usar comercialmente, escribime.

El programa no trae música. Bajar contenido de YouTube puede ir contra sus términos o contra las leyes de derechos de autor de tu país, así que usalo con material que tengas derecho a usar. Para tocar en público (bares, eventos) conviene revisar las licencias de ejecución pública que correspondan.

Está hecho con [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org/), [SponsorBlock](https://sponsor.ajay.app/), NumPy, SciPy y sounddevice. Los cambios de cada versión están en el [CHANGELOG](CHANGELOG.md), y para colaborar o reportar algo, [CONTRIBUTING.md](CONTRIBUTING.md).

## Tipografías

Las tarjetas del resumen usan Anton y DM Sans, ambas con licencia SIL Open Font License 1.1 (los textos de licencia están en `mezclon/fonts/`).
