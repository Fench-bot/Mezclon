# Seguridad

## Si encontrás un problema

No abras un issue público. Usá la pestaña Security > Report a vulnerability del repositorio, que es un aviso privado, o escribime por el contacto de mi perfil. Voy a contestar apenas pueda.

## Descargas

Bajá Mezclón solo desde la sección Releases de este repositorio. Cada release trae `SHA256SUMS.txt`; para comprobar tu descarga, en PowerShell:

```powershell
Get-FileHash .\Mezclon-win64.zip -Algorithm SHA256
```

El resultado tiene que ser igual a lo que dice `SHA256SUMS.txt`.

El ejecutable no está firmado digitalmente, así que Windows SmartScreen puede avisar la primera vez. Si el zip salió de este repositorio y la huella coincide, se puede seguir (Más información > Ejecutar de todas formas).

## Qué hace en tu equipo

Lee los archivos y carpetas que le des y guarda su configuración en `~/.mezclon/config.json`. No junta ni envía datos personales ni estadísticas de uso. El contador «Mis números» (minutos, sesiones, géneros) se guarda solo en tu compu, en `~/.mezclon/stats.json`, y no sale de ahí.

Si activás los pedidos de invitados, abre un servidor en tu red local (puertos 8765 en adelante) mientras dura la sesión. Solo acepta conexiones de redes privadas, cada sesión tiene links secretos nuevos y todo se cierra al apretar Detener. Si activás los avisos al celular con ntfy (apagado por defecto), el título de cada pedido nuevo se envía a ntfy.sh con un nombre de tema aleatorio; el link de administrador nunca se envía. Los controles del celular (pausa, volumen, lista, etc.) solo responden con el link de administrador, que es secreto y cambia en cada sesión; el link de los invitados no puede controlar nada. Windows va a preguntarte la primera vez si lo dejás usar la red privada.

Verificar tu copia: en «Acerca de» el botón «Verificar esta copia» compara la huella SHA-256 de `Mezclon.exe` con la que el autor publicó en el Release de esa versión (`SHA256SUMS.txt`). Si no coincide, el programa fue modificado o se dañó: volvé a bajarlo desde Releases. El mismo cuadro avisa si el archivo `LICENSE` falta o fue cambiado.

El servidor de invitados rechaza pedidos de tamaño absurdo o mal formados, y frena un rato a la dirección que prueba muchos links equivocados seguidos (para que nadie adivine el link de administrador).

Se conecta a Internet para tres cosas: descargar links de YouTube (yt-dlp), consultar SponsorBlock y buscar actualizaciones. Con el modo «Sin internet» activado no hace ninguna conexión a Internet (ni siquiera la prueba de si hay conexión); solo usa la red local si activás los pedidos de invitados.

La «Sesión de YouTube» (Configuración > Guardado e internet) viene desactivada. Si la activás, yt-dlp lee las cookies de YouTube del navegador que elijas (o de un cookies.txt) solo para leer playlists privadas o superar la verificación anti-robot: se usan en esta compu para hablar con YouTube, no se copian, no se guardan en la configuración (solo el nombre del navegador o la ruta del archivo) y no se envían a ningún otro lado.

Exportar a un pendrive solo copia lo que marcás en la ventana, al destino que elegís: no borra nada ni toca otras carpetas. En modo portátil (archivo `portable.txt` junto al programa) la configuración, los minutos y las descargas quedan en la carpeta `datos` del programa, y el actualizador nunca la borra.

## Actualizaciones

Al actualizar el programa no se abre ninguna ventana negra: el instalador es un script de unas pocas líneas que corre oculto, solo copia los archivos descargados sobre la carpeta del programa y lo vuelve a abrir. Es código abierto y se puede leer en `mezclon/updater.py` (`write_update_script`); el script lleva comentarios que dicen lo mismo. No toca nada fuera de la carpeta del programa.

Nunca se instala nada sin que lo aceptes. Se pueden desactivar en Configuración > Actualizaciones.

- Librerías (yt-dlp, NumPy, SciPy, sounddevice, imageio-ffmpeg): se consulta PyPI y solo cuentan versiones estables. Se descarga el paquete oficial, se comprueba su SHA-256 contra el que publica PyPI y se prueba en un proceso aparte antes de usarlo. Si falla, se descarta. Quedan en `~/.mezclon/libs`.
- Mezclón: se lee el feed público de Releases de este repositorio (no la API de GitHub) y solo cuentan las versiones estables; los pre-lanzamientos se ignoran. Se descarga `Mezclon-win64.zip`, se compara con `SHA256SUMS.txt` y, si no coincide o el zip trae rutas raras, se descarta. La instalación solo copia archivos encima de la carpeta, sin borrar nada.
