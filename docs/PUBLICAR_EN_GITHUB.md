# Cómo publicar Mezclón en GitHub (paso a paso)

Esta guía es para el autor del proyecto. No va en la página principal: se puede borrar después de publicar.

## 0. Antes de subir: completá tus datos

Buscá estos dos textos y reemplazalos en **todos** los archivos:

| Texto | Reemplazar por |
| --- | --- |
| `Nzzo` | tu nombre o seudónimo (aparece como titular de los derechos) |
| `Fench-bot` | tu usuario de GitHub |

En PowerShell, parado en la carpeta del proyecto:

```powershell
$nombre  = "Tu Nombre"
$usuario = "tu-usuario"
Get-ChildItem -Recurse -File -Include *.md,*.py,LICENSE | ForEach-Object {
  (Get-Content $_.FullName -Raw -Encoding UTF8).Replace('Nzzo', $nombre).Replace('Fench-bot', $usuario) |
    Set-Content $_.FullName -Encoding UTF8 -NoNewline
}
```

Comprobá que no quedó ninguno: `Select-String -Path *.md,*.py,LICENSE -Pattern "<TU"` (no debería devolver nada).

## 1. Crear el repositorio

1. Entrá a <https://github.com/new>.
2. **Repository name**: `mezclon`.
3. **Description**: `Mezclón: el DJ que mezcla solo. Mezcla tus canciones y playlists de YouTube en tiempo real (BPM, EQ y transiciones como un DJ).`
4. **Public**.
5. **No** marques "Add a README", ".gitignore" ni "license" (ya vienen en el proyecto).
6. *Create repository*.

## 2. Subir los archivos

> **Con todo el historial de versiones:** si querés que en GitHub aparezcan las diez versiones (0.1.0 a 0.10.0) con su fecha y su etiqueta,
> en vez de este paso usá el paquete `historial-mezclon` (script `crear_historial.py`, instrucciones en su `LEEME.txt`).
> Arma el repositorio con un commit por versión y lo subís con `git push -u origin main --tags`. Después seguí en el paso 3.

Si preferís empezar solo con la última versión:

Con [Git para Windows](https://git-scm.com/download/win) instalado, en la carpeta del proyecto:

```powershell
git init -b main
git add .
git commit -m "Mezclón 0.10.0"
git remote add origin https://github.com/TU-USUARIO/mezclon.git
git push -u origin main
```

(Si preferís no usar la consola: en la página del repo, *Add file > Upload files* y arrastrá todo el contenido de la carpeta, incluidas
`.github`, `assets` y `docs`.)

## 3. Ajustar la página del repositorio

En la página del repo, rueda de engranaje junto a **About**:

- **Topics**: `dj`, `music`, `audio`, `python`, `tkinter`, `youtube`, `beatmatching`, `equalizer`, `desktop-app`, `windows`.
- Marcá *Releases*; desmarcá *Packages* y *Deployments* si no los vas a usar.

En **Settings > General**:

- **Social preview > Upload an image**: subí `assets/social-preview.png` (1280×640). Es la imagen que se ve al compartir el link.
- **Features**: activá *Issues*; desactivá *Wikis* y *Projects* si no los usás.

En **Settings > Security**: activá *Private vulnerability reporting* (lo menciona `SECURITY.md`).

## 4. Publicar la primera versión (Release)

1. En tu Windows corré `build.bat`. Genera `dist\Mezclon-win64.zip` y `dist\SHA256SUMS.txt`.
2. Probá el `.exe` de `dist\Mezclon` antes de subirlo.
3. En GitHub: **Releases > Draft a new release**.
4. **Tag**: `v0.10.0` (*Create new tag*). **Title**: `Mezclón 0.10.0`.
5. En la descripción pegá el contenido de `docs/release-notes/v0.10.0.md`.
6. Arrastrá `Mezclon-win64.zip` y `SHA256SUMS.txt` a *Attach binaries*.
7. *Publish release*.

Si subiste el historial, repetí este paso por cada etiqueta (v0.1.0, v0.2.0...) con el texto de `docs/release-notes/vX.Y.Z.md`; el zip y el
`SHA256SUMS.txt` solo van en la última.

Para las versiones siguientes: actualizá `__version__` en `dj.py`, agregá la versión arriba de todo en `CHANGELOG.md` y escribí su nota en
`docs/release-notes/`. Después repetí los pasos 4.1 a 4.7 con el tag nuevo.

## 5. Protección: qué cubre y qué no

- La licencia **PolyForm Noncommercial** permite leer y usar el código sin fines comerciales, y prohíbe venderlo o usarlo comercialmente.
  Si alguien lo copia y lo vende, tenés base legal para pedir que lo bajen (por ejemplo, con un aviso de DMCA a GitHub o a la tienda donde lo publique).
- El nombre y el logo están reservados ([TRADEMARKS.md](../TRADEMARKS.md)): una copia no puede llamarse Mezclón.
- La gente descarga el `.exe` desde *Releases* con su huella SHA-256 para verificar que es el tuyo.
- Nada de esto **impide técnicamente** copiar el código: lo que se publica en un repo público se puede copiar. Si algún día querés protegerlo más,
  la opción es mantener el repo con solo README y Releases (código privado).
- Los textos legales los armé a partir de la licencia estándar de PolyForm y no reemplazan a un abogado; si vas a vender el programa, conviene consultarlo.

## 6. Checklist final

- [ ] Reemplazaste `Nzzo` y `Fench-bot`.
- [ ] Probaste `build.bat` y el `.exe` en tu Windows.
- [ ] Reemplazaste `docs/img/*.png` por capturas tuyas con música real (opcional, pero se ve mejor).
- [ ] Subiste la imagen de *Social preview*.
- [ ] Publicaste el Release con el zip y `SHA256SUMS.txt`.
