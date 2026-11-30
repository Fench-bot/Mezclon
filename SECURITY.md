# Seguridad

## Reportar un problema de seguridad

Si encontrás una vulnerabilidad, **no abras un issue público**. Usá la pestaña *Security > Report a vulnerability* del repositorio
(avisos privados de GitHub) o escribí al autor por el contacto que figura en su perfil. Respondemos lo antes posible.

## Descargas oficiales

- Bajá Mezclón **solo** desde la sección *Releases* de este repositorio.
- Cada release incluye `SHA256SUMS.txt`. Verificá la descarga en PowerShell:

  ```powershell
  Get-FileHash .\Mezclon-win64.zip -Algorithm SHA256
  ```

  El resultado tiene que coincidir con el de `SHA256SUMS.txt`.
- Los ejecutables no están firmados digitalmente, así que Windows SmartScreen puede mostrar una advertencia la primera vez.
  Si descargaste el zip desde este repositorio y la huella coincide, podés continuar (*Más información > Ejecutar de todas formas*).

## Qué hace el programa en tu equipo

- Lee los archivos y carpetas que vos elegís y guarda su configuración en `~/.mezclon/config.json`.
- Se conecta a Internet solo para descargar links de YouTube (yt-dlp) y consultar SponsorBlock.
- No recopila ni envía datos personales ni estadísticas de uso.
