# Historial de cambios

Qué cambió en cada versión de Mezclón, de la más nueva a la más vieja. Las versiones grandes (0.x.0) llevan nombre. Hasta la 0.9 el programa se llamaba DJ Inteligente.

## 0.42.1
- Actualizar quedaba en «Listo, reiniciando...»: `QApplication.quit()` no cerraba el programa con la barra de progreso abierta, así que los archivos no se copiaban. Afecta a 0.41.1 y 0.42.0.

## 0.42.0 «Para la pista»
- Botonera flotante (botón en Sonando): sirena, bocina, scratch, subida, aplausos, redoble y cuenta regresiva, generados en el programa (`efectos.py`), más audios propios (hasta 30 s); las páginas de 9 se agregan solas. Teclas 1 a 9, opción de bajar la música, suena también sin música y queda en la grabación. Disponible en el panel del celular.
- Buscar > Descubrir: sugerencias a partir de las mezclas de YouTube de lo que más escuchás (`descubrir.py`), con Escuchar, Agregar a lista y No me interesa.

## 0.41.1
- Actualizaciones: la búsqueda automática fallaba (`NameError` en `buscar_solo`); la ventana de actualizar se abría desde un hilo secundario y cerraba el programa (`en_ui`); tras descargar, no se reiniciaba. Afecta a 0.40.0 y 0.41.0: hay que instalar esta versión a mano.
- Ventana baja o angosta (por ejemplo 1366×768 al 125 %): se ocultan las listas del menú lateral, Invitados se desplaza, los decks se achican y «Guardar Sonando como…» pasa a «Más».

## 0.41.0 «Al bolsillo»
- «Pasar al celular» (menú de una lista): arma un archivo `.mezclon` con canciones, orden y portada (`paquete.py`; convierte a m4a lo que el iPhone no lee) y lo entrega por QR en el Wi-Fi (`envio.py`, link con clave, solo mientras la ventana está abierta) o como archivo.
- «Lista recibida»: abre un `.mezclon` de Mezclón Móvil; los temas de YouTube quedan como lista y los demás en «Mezclón recibidas», cargados en Sonando.
- Actualizaciones: se buscan al abrir y cada 3 horas; una búsqueda fallida no cuenta, y con música sonando solo avisa.
- Necesita Mezclón Móvil 0.7.0.

## 0.40.0 «Media vuelta»
- Decks de medio disco: información y avance arriba, disco asomando desde abajo; la mesa es más baja y entra más lista.
- «Anterior» (`DJ.prev_track`): pasados 3 s reinicia el tema; antes, mezcla hacia el que sonó antes y después sigue con el que estaba sonando. Atajo Ctrl + ←.
- La flecha de pasar reemplaza al botón «Mezclar ya»; en Sonando se quitan «Iniciar» y «Pausar» (están en la barra de abajo).
- La barra de abajo muestra BPM y el tema que sigue; animaciones livianas en sus íconos y en las portadas del menú lateral.

## 0.39.0 «Cara nueva»
- Interfaz nueva en Qt (PySide6) en `mezclon/qt/`; reemplaza por completo a la de tkinter (`gui.py` y `tutorial.py` se quitan). El motor (`core.py`) y los datos en `~/.mezclon` no cambian.
- Menú lateral con Invitados y aviso de pedidos pendientes; acciones secundarias en menús «Más»; configuración en pestañas con buscador; tutorial más corto.
- Red de seguridad al arrancar: si la vez anterior la ventana no llegó a abrir, usa dibujo por software y avisa.
- `build.bat` prueba el `.exe` recién armado (`--selftest`) antes de empaquetar; el instalador pide Windows 10 1809 o más nuevo (lo que pide Qt 6).
- Nuevo `THIRD_PARTY.md` (Qt y PySide6 se usan bajo LGPL v3).
- Capturas y banner nuevos.

## 0.38.0 «Tu lista, como en Spotify»
- Doble clic en un tema de una lista (Biblioteca): `DJ.play_list_from` reemplaza la cola por la lista, arranca en ese tema y `pick` elige el resto entre los de esa lista que mejor mezclan (`list_random`); al agotarlos vuelve a empezar sin repetir. Si el tema elegido todavía se analiza, espera hasta 90 s en vez de arrancar con otro.
- Botones «Reproducir» y «Aleatorio IA» en el encabezado de la lista.
- Icono de la ventana: `icon.set_window_icon` arma un .ico con varios tamaños (16 a 256) desde el logo y lo aplica con `iconbitmap(default=...)`, más el AppUserModelID para la barra de tareas; antes quedaba el de tkinter.
- Prueba nueva: test_lista_ia.

## 0.37.0 «Presentación nueva»
- README reescrito (solo español): banner nuevo, capturas del programa con datos de ejemplo en tema oscuro y claro, qué hace distinto al DJ, cómo instalar y app móvil.
- Nuevas capturas en `docs/img/` (se quitaron las viejas) y nuevo `assets/banner.png` y `assets/social-preview.png`.
- Sin cambios en el programa.

## 0.36.0 «Solo listas»
- Biblioteca: se quita la pestaña «Canciones» y el chip «Canciones» de la barra lateral; queda solo Listas. «Buscar en YouTube» pasa a la pantalla Buscar del menú lateral (el Notebook interno ya no muestra pestañas).
- Arreglo: los botones de la parte de abajo de Listas y de Buscar quedaban fuera de pantalla cuando la ventana era baja (la tabla con filas de 58 px pedía más alto del que había). Ahora se empaquetan primero, anclados abajo.
- Agregar link o playlist y «Agregar a una lista» de la búsqueda preguntan siempre a qué lista van (`ask_list`); los temas de YouTube quedan guardados en la lista elegida (`DJ.add_links(..., to_list)`, `Listas.append`). Los archivos de la compu siguen yendo a Sonando porque las listas guardan solo temas de YouTube.
- Inicio: «Escuchadas recientemente» pasa a ser de listas (`Listas.touch/recientes`, campo `last` en `listas.json`) y «Tus listas» ordena las fijadas primero.
- La barra lateral ordena las listas por «Reciente» (más escuchadas hace poco primero), A–Z o «Más temas».
- Pruebas: test_agregar_lista (nueva), test_listas_meta (recientes/append), test_arranque_gui actualizado.

## 0.35.0 «Mezclón más inteligente»
- Autoevaluación de mezclas (`mezclon/evaluar.py`): en cada transición a tempo se mide la correlación entre los ataques de A y los de B (pegados a la grilla de beats) con desfases de hasta ±120 ms; si hay un desfase claro se corrige (`Plan.dphase`, aplicado en `Engine._begin`). Se guarda la envolvente de ataques en `Info.onset`.
- Memoria de casos (`~/.mezclon/mezclas.json`): por par de temas (desfase promedio y calidad) y por tipo de caso (diferencia de tempo x choque de tonalidad), con la calidad de cada técnica; `choose_move` pondera con eso (0,6 a 1,4). Si un par ya salió mal dos veces y vuelve a salir mal, se mezcla libre sin forzar el ritmo.
- Aprender de vos (`mezclon/gusto.py`, `~/.mezclon/gusto.json`): cuenta cuándo dejás sonar un tema y cuándo lo salteás (Mezclar ya antes de la mitad, Saltar el próximo); penaliza en `pick` y en el orden automático.
- «Ordenar por mezcla» (`DJ.auto_order`): orden voraz por tempo, tonalidad y energía; no mueve lo que suena ni el siguiente.
- Emojis de diálogos reemplazados (ojo de la clave, marcas de la lista, fijadas, estado offline).
- Pruebas nuevas: test_evaluar; test_core cubre `auto_order` y `Gusto`.

## 0.34.0 «Tu lista, a tu manera»
- Cola editable: arrastrar y soltar un tema en la lista cambia su lugar (`DJ.move_entry`); lo anota en la fila, que queda ordenada como la lista. El tema que suena y el siguiente quedan fijos y nada se cuela antes de ellos. Con orden por columna o filtro activos no se arrastra (avisa).
- Compartir listas por código (`mezclon/compartir.py`): `MEZCLON1:` + JSON comprimido con nombre, descripción, orden, id y título de cada tema y miniatura de la portada propia. Importar desde el buscador de arriba (pegar el código) o desde ＋ Agregar música > Lista compartida. Se valida todo lo que llega (tamaños máximos, ids de YouTube, JPEG real, protección contra «bombas» de compresión).
- El aviso de errores ignora los de más de 7 días.
- Pruebas nuevas: test_compartir, test_compartir_gui, test_arrastrar_gui; test_core cubre `move_entry`.

## 0.33.0 «Identidad propia»
- Íconos propios (`mezclon/iconos.py`, 42 íconos dibujados con PIL en el color del tema y un detalle de acento) en lugar de emojis en el menú lateral, la barra de arriba, la barra de abajo, los botones y los menús contextuales.
- Barra de título y borde nativos pintados con los colores del tema (Windows 11: color de barra, texto y borde; Windows 10: barra clara u oscura).
- Pantalla completa: los decks tienen un alto máximo y el resto es para la lista de canciones; F11 alterna pantalla completa.
- La ventana recuerda tamaño, posición y si estaba maximizada. Tamaño mínimo 1100 px de ancho.
- El título de la ventana muestra el tema que suena.
- Al cerrar con música sonando, pregunta antes de cortarla.
- Botones de la barra de abajo más angostos para que entren con ícono.

## 0.32.0 «Ordenado»
- Biblioteca absorbe a «Listas»: pestañas Listas · Canciones · Buscar en YouTube; el menú lateral queda en Inicio, Buscar, Biblioteca y Sonando (atajos Ctrl+1 a 4).
- Un solo botón «Agregar música» en el menú lateral (YouTube, archivos sueltos, carpeta, Mi música) en lugar de cuatro botones en Sonando.
- Volumen 0–100 (50 por defecto, pasos de 1; rueda ±2; Ctrl+↑/↓ ±2). El motor sigue en 0–1.
- Modo claro: textos y colores de acento más oscuros para mejor contraste.
- Desplazamiento con touchpad (saltos chicos acumulados) y rueda en listas, tablas, textos y páginas con barra.
- Modo ahorro de energía (Configuración > Apariencia): la mesa se redibuja menos y las tareas de fondo se espacian.
- Aviso de error al abrir si el programa se cerró mal: muestra el informe (sin rutas personales) y, si aceptás, abre un Issue de GitHub ya escrito. No se envía nada solo.
- Videos no disponibles (privados o borrados): mensaje claro.
- `build.bat` elige Python 3.13/3.12/3.11/3.14 (la 3.15 no tiene motor para el Paquete IA) y rehace el `.venv` si hace falta.

## 0.31.0 «Más liviano»
- Mesa de DJ: no se redibuja si no se ve (otra pantalla o ventana minimizada) ni si no cambió nada; con música, la parte fija (paneles, degradé, discos) se dibuja una sola vez y los textos se reutilizan (−60 % de trabajo por cuadro).
- Portadas: una sola descarga del original por video (los tamaños salen de ahí, `<id>_src.jpg`) y corte de 2 minutos tras 3 fallas seguidas de red.
- Actualizaciones automáticas: como máximo cada 12 horas (antes, 6 consultas en cada apertura).
- Páginas de invitados y admin: pausan la consulta con la pestaña oculta, no redibujan si la respuesta es idéntica y espacian las consultas cuando no pasa nada.
- Barra de abajo: columnas que no se recortan; progreso con el tiempo total siempre visible.
- Código sobrante eliminado (`show_biblioteca`, importación sin usar). Informe de la auditoría en `docs/AUDITORIA-0.31.md`.

## 0.30.0 «Estilo reproductor»
- Barra superior: atrás / adelante / inicio, buscador central (Ctrl+K) y Configuración.
- Barra inferior en tres zonas: lo que suena (portada, título, BPM y tono), controles con progreso y tiempos, Modo DJ + volumen + herramientas.
- «Tu biblioteca» a la izquierda: filtros Listas / Canciones, buscador, orden, vista lista o cuadrícula, colapsable a solo portadas.
- Listas personalizables: nombre, descripción y portada (de un tema o imagen propia en `DATA_DIR/portadas`), fijar, duplicar, eliminar; menú de clic derecho en la barra lateral, Inicio y Listas.
- ▶ al pasar el mouse sobre las portadas de Inicio; clic derecho en canciones (agregar a Sonando o a una lista guardada).
- Atajos nuevos: Alt+← / Alt+→ (pantalla anterior / siguiente) y Ctrl+K (buscador). `listas.json` pasa a versión 2 con `meta` (se lee igual el formato anterior).

## 0.29.0 «Portadas y páginas nuevas»
- Portadas de YouTube en Inicio, Biblioteca y Listas; se guardan en `DATA_DIR/thumbs` (máx. 600, ~10-20 KB cada una).
- Atajos: Ctrl+1…5 (pantallas), Ctrl+F según la pantalla, Ctrl+D (Modo DJ), Ctrl+, (Configuración), Ctrl+→ (mezclar ya).
- Páginas del celular rediseñadas (invitados y administrador): barra inferior, mini reproductor con portada, resultados con portada y duración, modo claro/oscuro automático.
- Panel del DJ: «Agregar» ahora tiene YouTube, Biblioteca y Listas guardadas.

## 0.28.1 «Configuración ordenada»
- Configuración por secciones: Audio, Ecualizador, DJ y mezcla, Biblioteca y caché, Invitados y pedidos, Apariencia y Avanzado.
- Buscador de opciones (arriba a la derecha): te lleva a la pestaña donde está lo que buscás.
- «Mi música» y «Pendrive» pasan a Biblioteca y caché; Pedidos se une con Invitados.

## 0.28.0 «Reproductor»
- Menú lateral con Inicio, Buscar, Biblioteca, Listas y Sonando; Configuración también pasó al menú.
- Inicio: buscador, tus listas, escuchado hace poco y sugerencias que mezclan con el tema que suena.
- Listas propias (`listas.json`): guardar la cola actual con nombre, cargarla, sacar temas, borrar.
- Biblioteca y búsqueda de YouTube son pantallas del menú (antes ventana aparte).
- Interruptor «Modo DJ»: apagado, reproduce tema a tema con fundido corto de ~2,5 s.
- Pendiente para la siguiente: Configuración separada por secciones.

## 0.27.0 · «Buscador»

- Pestaña «Buscar en YouTube» dentro de la Biblioteca: portada, canal, duración y marca de «ya en tu biblioteca».
- «Agregar a la lista» o «Solo a la biblioteca».

## 0.26.0 · «Biblioteca»

- Biblioteca permanente de links (botón «📚 Biblioteca»): se acuerda de cada tema con BPM, tono y reproducciones.
- «Guardar offline» por tema y tope de espacio para las descargas temporales (1, 2, 5, 10 GB o sin límite).
- Primera etapa del Mezclón 2.0.

## 0.25.2

- «Acerca de»: enlace, botones y QR de Mezclón Móvil (la versión web para celular).

## 0.25.1

- Los temas suenan casi completos antes de mezclar (~80-85 %).
- Mezclas más cortas (~8-10 s).
- Cambio de tempo limitado a ~5 % y vuelta rápida a la velocidad original.

## 0.25.0 · «Armonía y energía»

- Tonalidad con más peso al elegir el siguiente tema y aceptando el salto de energía (+2).
- Curva de energía del set (Ola, Subida, Pico, Sin curva) en Configuración.
- Transiciones nuevas: Mezcla con eco y Corte de graves.

## 0.24.1 · 13 de diciembre de 2026

- El tutorial arranca solo al abrir: completo en una instalación nueva, y el de lo nuevo (con paso «Nuevo: el tutorial») al actualizar, después de la ventana de novedades.

## 0.24.0 · «Tutorial» · 12 de diciembre de 2026

- Tutorial interactivo (`mezclon/tutorial.py`): oscurece la ventana, deja libre lo que hay que tocar y muestra un mensaje al lado. Completo en la primera apertura; al actualizar se ofrece el recorrido de lo nuevo desde la ventana de novedades; «Ver tutorial» en Acerca de.
- Cartelito «Cargando…» al arrancar.
- Limpieza: se quitaron `LOUD_TARGET`, `DJ._in_use`, `last_summary`, `VIOLET`, `paused_s` y un import sin uso.
- Prueba nueva: `test_tutorial.py` (necesita pantalla; se omite si no hay).

## 0.23.0 · «Sin voz» · 12 de diciembre de 2026

- Se quitó la voz de Mezclón (código, configuración, descargas, `tools/build_voice_pack.py` y sus pruebas). Sigue lo demás de la 0.21: vista previa, motor visible, diagnóstico e instalador.
- `tools/build_ia_pack.py --solo-manifest` arma el manifest con un `beat.onnx` ya exportado (sin volver a exportar el modelo).
- `test_voz.py` pasa a `test_preview.py` (vista previa y diagnóstico).

## 0.22.0 · «Más voces» · 12 de diciembre de 2026

- Catálogo de voces por país y género (AR, MX, ES, EN-US, EN-GB) en `tools/build_voice_pack.py`; el manifest lleva `lang` y `gender`.
- Barra de progreso, MB y botón Cancelar al descargar una voz.
- Frases por idioma y pronunciación de España (θ); inglés con diccionario propio para las frases de Mezclón.
- Arreglo: «onnxruntime has no attribute SessionOptions» (carga del motor con candado y prueba real).
- Arreglo: la voz elegida sin descargar se borraba del selector.

## 0.21.1 · 12 de diciembre de 2026

- Arreglo: el manifest del Paquete IA guardado en cp1252 (tildes) hacía fallar la instalación con «utf-8 codec can't decode byte 0xe1». Se lee igual y las herramientas lo escriben en UTF-8.

## 0.21.0 · «Mezclón al micrófono» · 12 de diciembre de 2026

- Vista previa de la próxima mezcla por auriculares o segunda salida; «Cambiar técnica».
- La pantalla principal indica si usa el motor Mezclón IA o el clásico.
- Mezclón con voz (beta, apagada por defecto): voces Piper ONNX que se bajan con el Paquete IA, selector con prueba, frases propias, la música baja mientras habla.
- Exportar diagnóstico (zip sin datos privados) y `crash.log`.
- Instalador con Inno Setup (`installer/`), herramienta `tools/build_voice_pack.py`.
- Arreglo: la vista previa arrancaba desde el principio del tema si la mezcla quedaba lejos.
- Prueba nueva: `test_voz.py`.

## 0.20.3 · 10 de diciembre de 2026

- Wrapped editable: ventana «Textos del resumen» antes de generar las imágenes (título, encabezado y despedida del ticket, frase del ritmo), botón «Editar textos» en las tarjetas y tipo de sesión «Escuchando yo solo».
- Los textos por defecto dependen del momento del día (mañana, tarde, noche) y de la sesión; ya no dice «fiesta» a las 3 de la tarde.
- Prueba nueva: `test_wrapped_texto.py`.

## 0.20.2 · 9 de diciembre de 2026

- El Paquete IA ya no se cierra con playlists: el modelo se usa de a una pasada por vez (dos hilos juntos hacían fallar onnxruntime con «access violation»).
- Marca de seguridad: si el programa se cerró usando el modelo, se desactiva la placa de video (o el paquete, si ya iba en CPU).

## 0.20.1 · 9 de diciembre de 2026

- El análisis de ritmo nuevo se protege solo: ante cualquier falla se vuelve a la grilla fija y no se cierra el programa.
- Videos de más de 20 minutos usan grilla fija (sin seguimiento fino).
- Registro de errores: `crash.log` en la carpeta de datos, incluye cierres bruscos.

## 0.20.0 · Motor 2 · 9 de diciembre de 2026

El DJ se rehízo de cero: entiende el ritmo y la forma de cada tema para elegir dónde y cómo mezclar. Configuración se recorre con la rueda del mouse.

- Configuración con desplazamiento (rueda del mouse y barra) y ventana que se ajusta a la pantalla.
- Nuevo `ritmo.py`: grilla de beats por programación dinámica que acompaña los cambios de tempo (bandas en vivo, cumbia, rock); los temas con tempo que se mueve ya no quedan sin grilla confiable.
- Nuevo `forma.py`: energía, graves y «presencia de voz» por compás, entrada de la base (intro) y cierre (outro), cambios de sección.
- `mixing.py` reescrito: el punto de salida se elige entre los compases candidatos puntuando que no se pisen dos voces, que A esté en su cierre o en un cambio de sección y que caiga en inicio de frase; la técnica se pondera por tonalidad, energía y tempo del par.
- `engine.py`: tempos medidos en el punto de mezcla y el tema que entra sigue los beats del que sale durante el solape.
- Paquete IA opcional (`aipack.py`): modelo de beats/compases en ONNX que se baja una vez (con firma SHA-256), CPU o placa de video automática con respaldo, y vuelta al análisis propio ante cualquier falla. `tools/build_ia_pack.py` arma el paquete.
- Pruebas nuevas: `test_motor2.py` y `test_aipack.py`.

## 0.19.0 · Sin internet, sin drama · 8 de diciembre de 2026

Mezclón ahora funciona sin internet de punta a punta, el celular del administrador muestra el QR, avisa de las canciones repetidas, se puede saltar de género en plena fiesta, el volumen entre temas quedó más parejo y el resumen de la noche se rediseñó.

- modo sin internet: botón abajo en la ventana («📶 En línea · tocá para trabajar sin internet») y opción en Configuración > Guardado e internet > Uso de internet. Con el modo activado no hace ninguna conexión: suena lo que ya está en la compu o ya bajado, no busca actualizaciones y los temas de YouTube sin bajar quedan «sin internet» esperando. En Automático, si se corta internet (dos pruebas seguidas fallidas) pasa solo a sin internet y avisa; al volver, reintenta lo pendiente y se lo dice. Los invitados siguen pudiendo entrar por la red local: sin internet buscan entre los temas que ya están en la lista y el pedido pasa como próximo al aprobarlo
- QR de invitados en el celular del administrador: pestaña nueva «QR» en el panel; muestra el QR (blanco y negro, grande) y el link, con botón para copiarlo. Solo se ve con el link de administrador
- canciones repetidas: si dos canciones parecen la misma (mismo título limpio en otro archivo o carpeta, o suenan igual aunque se llamen distinto), una ventana te muestra las dos con su origen, tamaño y duración y elegís cuál eliminar de la lista (o dejar las dos). Aparece sola cuando termina de cargarse la tanda, y el botón «Buscar duplicados» revisa toda la lista cuando quieras. El archivo nunca se borra de tu compu. El mismo archivo o el mismo video de YouTube repetido se sigue omitiendo sin preguntar
- saltar de género en plena sesión: al elegir un género (en la ventana o desde el celular) y haber temas de ese género, el que suena termina y el próximo ya es de ese género; «Mezclar ya» pasa enseguida. Cada tema conserva su estilo de mezcla, no hace falta volver a analizar nada. Cuando no quedan temas de ese género avisa y sigue con el resto (con «Repetir lista» vuelven a empezar los del género). Un género sin temas propios funciona como antes: mezcla todo con ese estilo. «Automático» vuelve a todo
- volumen entre temas: ahora se elige el volumen general de la fiesta (Bajo, Normal o Alto) en Configuración > General, hay una nivelación suave dentro de cada tema (sube un poco los tramos flojos y baja un poco los muy fuertes, hasta 2,5 dB; se puede apagar) y un limitador nuevo en la salida: los temas que se suben para igualar no distorsionan
- Mezclón Wrapped rediseñado: seis pósters verticales 9:16 (portada, tiempo, géneros, pedidos, mezclas y ticket de la noche), cada uno con su color y su dibujo hecho con los datos de la sesión (una barra por tema, palabras del tamaño de cada género, un dial de tempo, un ticket con código de barras). Tipografías Anton y DM Sans (licencia OFL) incluidas en el programa. Se guardan como PNG, de a una o todas juntas
- internet: una sola prueba fallida ya no alcanza para dar por caída la conexión
- pruebas nuevas: sin internet (manual, detectado, reintento y pedidos de invitados), QR del administrador, duplicados, cambio de género, volumen (nivel, nivelación y limitador) y pósters del resumen con casos extremos; traducción al inglés

## 0.18.1 · 7 de diciembre de 2026

Arreglo de las playlists de YouTube que decían «vacía o privada», y se pueden pegar varios links juntos.

- el motivo real: antes cualquier falla se mostraba como «La playlist está vacía o es privada». Ahora una ventana te dice qué pasó (privada, YouTube pide verificar que no sos un robot, la playlist no existe o fue borrada, sin internet, o todos sus videos son privados o borrados) y qué hacer
- mezclas de YouTube («Mix», links con list=RD…): ahora se pueden agregar (hasta 50 temas) y se leen desde el video, que es como YouTube las entrega
- videos privados o borrados dentro de una playlist: se omiten y el resumen te dice cuántos eran, en vez de dar la playlist entera por vacía
- playlists privadas: la solución más simple es ponerla «No listada» en YouTube. Además, en Configuración > Guardado e internet > «Sesión de YouTube» podés elegir tu navegador (Firefox es lo más confiable; Chrome y Edge pueden fallar) o un archivo cookies.txt, y Mezclón lee la playlist con tu sesión. La sesión se usa solo en esta compu para hablar con YouTube; no se guarda ni se envía a otro lado. Si no se puede leer, sigue sin ella y avisa. Viene desactivada
- el botón «Link YouTube / Playlist» ahora abre una ventana donde pegás uno o varios links (videos y/o playlists, uno por línea); sirve como plan B cuando una playlist no se deja leer
- los problemas con playlists se muestran en una ventana (la barra de estado dura pocos segundos y se pisaba)
- pruebas nuevas con YouTube simulado: motivos de error, mezclas, videos ocultos, sesión del navegador (y qué pasa si no se puede leer), pegado de varios links y avisos; traducción al inglés

## 0.18.0 · Con poca señal · 6 de diciembre de 2026

Mezclón ahora aguanta el wifi malo y el internet por antena: baja menos datos, no se cuelga y la música no depende de la conexión.

- modo de ahorro automático: Mezclón mide la velocidad de las bajadas; si la conexión es lenta (o falla seguido) baja versiones livianas de las canciones (2 o 3 veces menos datos) y vuelve solo a la calidad normal cuando mejora. Se puede dejar fijo en Configuración > Guardado e internet > Uso de internet (Automático, Normal o Ahorro de datos); con Ahorro tampoco busca actualizaciones solo
- bajadas ordenadas: de a una cuando la conexión es lenta (la primera canción llega antes que si se bajaran todas a la vez) y los pedidos de invitados y la fila del anfitrión pasan adelante; antes, una bajada trabada frenaba a todas las demás y hasta el análisis de tus archivos
- tiempos máximos y reintentos: una bajada colgada ya no se queda esperando para siempre; reintenta (hasta 3 veces) y, si no hay internet, queda marcada y se reintenta sola cuando vuelve. Los videos borrados o privados no se reintentan. La lista muestra el avance («descargando 43 %»)
- temas ya bajados sin internet: si una canción ya estaba bajada, volver a agregarla no usa internet
- pedidos de invitados con pocos datos: el aviso al anfitrión llega enseguida (antes esperaba una consulta pesada a YouTube), las búsquedas repetidas se contestan sin internet, con conexión lenta se hace una sola consulta con menos resultados y las miniaturas son más chicas; las búsquedas fallan rápido en vez de dejar el celular esperando
- la música en vivo no se entrecorta por bajar o analizar: esos trabajos corren con prioridad un poco menor
- pruebas nuevas con una conexión lenta y cortes simulados (bajada lenta real, conexión colgada, reintentos, orden de la fila, caché sin internet y pedidos con consulta lenta)

## 0.17.0 · Tu música, a donde vayas · 6 de diciembre de 2026

Armá tu carpeta de música una sola vez y llevátela a cualquier compu en un pendrive; y desde el celular ahora también podés agregar temas y playlists.

- panel del celular, pestaña nueva «Agregar»: buscás un tema por nombre (o pegás un link de un tema o de una playlist de YouTube) y entra directo a la lista, sin esperar pedidos y aunque los pedidos estén cerrados. Elegís el género de lo que agregás (o «Detectar solo»), y si querés podés pasar la fiesta a ese género para que suene otro estilo
- primera vez: Mezclón te ofrece crear una carpeta «Música Mezclón» con una subcarpeta por género (Bachata, Cumbia, Rock, Reggaetón…) en el lugar que elijas; ponés las canciones donde corresponda y no tenés que armar nada a mano. Si ya hay una en un pendrive conectado, te ofrece usar esa
- botón «🎵 Mi música» (arriba) y pestaña Configuración > Mi música: carga todo lo de la carpeta y toma el género del nombre de cada subcarpeta. Si cambió la letra del pendrive (E:, F:…), la encuentra sola
- Configuración > Mi música > «Exportar a un pendrive…»: copia a la unidad que elijas (1) el programa completo en la carpeta «Mezclon», que funciona desde el pendrive sin instalar nada (modo portátil: configuración, minutos, descargas y actualizaciones quedan en el pendrive y no deja nada en la otra compu), (2) la carpeta «Música Mezclón» con sus subcarpetas de género, afuera de la del programa, para cuando la otra compu ya tiene Mezclón, y (3) si querés, tus canciones actuales. Antes de copiar revisa que haya lugar
- modo portátil: si al lado del programa hay un archivo portable.txt, todo se guarda en la carpeta «datos» del programa; borrar ese archivo lo desactiva
- pruebas nuevas: carpetas por género, exportación (incluido sin lugar y repetida), modo portátil, agregar desde el celular (un invitado no puede) y traducción al inglés

## 0.16.0 · Resumen de la noche · 5 de diciembre de 2026

Mezclón ahora te cuenta cómo fue la fiesta, habla inglés y las actualizaciones dejaron de abrir ventanas negras.

- resumen de la sesión: al apretar Detener aparece una ventana con tarjetas (cuánto sonó, qué género pasó más, pedidos de invitados y quién pidió más, mezclas, tempo, el tema más largo) y un título según cómo fue la noche; se guarda como imagen PNG para compartir (una tarjeta o todas juntas). «Mis números» tiene el botón «Ver la última sesión». Se puede apagar en Configuración > General
- inglés: Configuración > General > Idioma / Language (se aplica al reabrir). Traduce el programa y las páginas del celular (invitados y administrador, que eligen idioma según el celular). Si Windows está en inglés, arranca en inglés; la documentación sigue en español
- el nombre al pedir ahora es opcional si querés: Configuración > Invitados > «Pedir el nombre a quien pide un tema». Sin nombre, el pedido aparece sin nombre
- actualizaciones sin ventanas negras: el instalador de la actualización corre oculto (antes se abría una consola vacía). La ventana de progreso explica que solo copia los archivos nuevos del programa, que no instala nada más y que el código es abierto (mezclon/updater.py)
- arreglo: el resumen guardado se muestra en el idioma elegido en ese momento
- se agregó Pillow (para dibujar las tarjetas); si faltara, el resumen se muestra en texto
- pruebas nuevas: resumen, nombre opcional, inglés completo (cada frase tiene traducción, los textos con %d/%s coinciden y el JavaScript traducido es válido) y el instalador de actualizaciones

## 0.15.1 · 5 de diciembre de 2026

Limpieza, más seguridad y el programa partido en módulos. No cambia cómo se usa, salvo lo que sigue.

- el programa ya no es un solo archivo gigante: el código está en la carpeta mezclon/ (motor, DJ, interfaz, invitados, actualizador…). Si un módulo falla, es mucho más fácil encontrarlo y arreglarlo sin tocar el resto
- tema claro: ahora la mesa (los decks, el mezclador y los vúmetros) también se ve clara, con fondo blanco y el degradé cian y magenta de siempre
- panel del celular: si se corta la conexión con la notebook avisa «sin conexión», reintenta solo y se recupera cuando vuelve
- «Acerca de» muestra si el archivo LICENSE está completo y tiene el botón «Verificar esta copia», que compara el programa con la huella oficial publicada en GitHub para esa versión
- el servidor de invitados frena a quien prueba links al azar y rechaza pedidos mal formados; un celular que se desconecta ya no llena la consola de errores
- si la grabación del set se corta (disco lleno, por ejemplo) ahora te avisa y guarda lo que alcanzó a grabar; si el disco se atrasó y se perdió audio, también lo avisa
- se sacó código que no se usaba
- carpeta tests/ con pruebas automáticas (python tests/run_all.py)

## 0.15.0 · Mezclón en tu bolsillo · 4 de diciembre de 2026

Mezclón en tu bolsillo: casi todo se maneja ahora desde el celular, y la lista de la notebook se volvió mucho más cómoda.

- el panel de administrador del celular tiene tres pestañas (Pedidos, Control y Lista): pausa, volumen, «Mezclar ya», «Saltar el próximo», pausa de emergencia (baja a cero y pausa), género de la fiesta, abrir o cerrar los pedidos, un mensaje para los invitados, y ver y reordenar lo que viene (subir, bajar, poner como siguiente, favorito, silenciar, sacar)
- también muestra qué suena, cuánto falta, la batería de la notebook (solo para mirar) y si hay internet; si un tema falla, te avisa
- los controles del celular siguen funcionando con el Modo fiesta puesto
- los invitados tienen que poner su nombre para pedir, ven en vivo en qué anda su pedido («es el próximo», «suena en unos 6 min», «ya sonó») y leen tu mensaje; en la notebook los pedidos se marcan con 👥 y «pidió Mica»
- favoritos ★: tienen la misma ventaja que los pedidos para sonar antes (solo si mezclan bien) y se recuerdan entre sesiones
- clic derecho en un tema: tocar a continuación, arrancar desde acá, favorito, silenciar en esta sesión; doble clic para arrancar desde ese tema
- lista: buscador, orden por columna, y se pueden arrastrar archivos y carpetas desde el Explorador
- atajos de teclado (F1 los muestra): Espacio pausa, N mezcla ya, S salta el próximo, F favorito, M silenciar, Ctrl+↑/↓ volumen, Ctrl+P pausa de emergencia
- tema claro (Configuración > General; se aplica al reabrir)
- botón «Probar sonido» para chequear los parlantes antes de empezar
- «Mis números» (abajo a la derecha): minutos de música sonando, sesiones, temas mezclados, pedidos y géneros más pasados; se suma solo y se guarda entre sesiones y actualizaciones
- arreglo: con «Repetir lista» activado, cuando ya habían sonado todos los temas la música podía cortarse; ahora vuelve a empezar

## 0.14.1 · 3 de diciembre de 2026

Arreglo de las actualizaciones automáticas y novedades al actualizar.

- las actualizaciones del programa ya no fallan con «HTTP Error 403: rate limit exceeded»: Mezclón mira ahora la página pública de Releases de GitHub, que no tiene ese límite
- al abrir, busca a la vez las librerías y la versión nueva de Mezclón, y el aviso aparece en unos 5 segundos como mucho
- al decir que sí aparece la ventana «Actualizando programa» con una barra de avance: descarga, verificación e instalación
- cuando el programa se reinicia ya actualizado, muestra una ventana con las novedades de la versión (y de las que te saltaste)

## 0.14.0 · Cada fiesta distinta · 3 de diciembre de 2026

Una versión para que cada fiesta suene distinta y el programa se vea más de Mezclón.

- cada sesión arranca con un tema al azar, sin repetir los de las últimas sesiones, y el próximo tema se sortea entre los 4 que mejor mezclan (nunca uno que choque); con la mezcla inteligente apagada se respeta el orden de la lista
- la interfaz lleva los dos colores de Mezclón, cian y magenta: botones, pestañas, listas, selecciones, controles deslizantes, títulos de Configuración y una franja de color arriba; los decks tienen un degradé suave de su color
- el deck 2 ahora es el espejo del deck 1: el disco queda a la derecha y los datos (BPM, SYNC, CUE y medidor) a la izquierda
- nuevo «Acerca de» (abajo a la derecha) con la versión, el creador y la licencia
- el aviso de un pedido nuevo ya no suena en la compu ni corta la música: solo parpadea la barra de tareas y se marca en el botón Invitados; el sonido queda para el celular de administrador si lo activás
- la ventaja de los invitados y los avisos ahora se ajustan en Configuración > Pedidos

## 0.13.1 (beta) · 2 de diciembre de 2026

Mejoras a los pedidos de invitados.

- la página del QR recomienda pedir temas del género que está sonando y marca en los resultados los que parecen de otro género
- en el panel de administrador y en la lista de la notebook ves de qué género es cada pedido; si no coincide con el de la fiesta, queda marcado
- aviso por cada pedido nuevo: sonido y parpadeo en la barra de tareas de la notebook, y sonido, vibración y título parpadeante en el panel del celular (hay que tocar «Activar avisos» una vez)
- opcional: aviso al celular con la app ntfy, que llega aunque el celular esté bloqueado (necesita internet)
- los temas pedidos por invitados tienen una ventaja para ser el próximo (25 % por defecto, se cambia en Configuración > Pedidos), solo si se mezclan bien con el que suena y son del género de la fiesta
- el género de un pedido se adivina por título, canal y etiquetas del video, así que a veces queda «sin identificar»

## 0.13.0 · Pedí tu tema (beta) · 2 de diciembre de 2026

Primera versión beta de los pedidos de invitados: la gente de la fiesta pide temas desde el celular y vos decidís cuáles entran.

- al apretar Iniciar sale un QR nuevo; los invitados lo escanean (mismo Wi-Fi), buscan por nombre o pegan un link de YouTube y eligen cuál es
- solo aparecen versiones originales: prefiere el canal del artista o «Artista - Topic», versión audio, y descarta videoclips cuando hay audio, en vivo, covers, remixes, lyrics y compilados
- cada pedido espera tu aprobación, en la notebook o desde un link de administrador (se ve oculto como una contraseña y se muestra con el ojito)
- los temas muy largos se rechazan solos; el máximo depende del género y se cambia en Configuración > Invitados
- con la tapa de la notebook cerrada sigue sonando sin suspenderse (opcional, con aviso de calor); al terminar, Windows vuelve a como estaba
- los links de la sesión dejan de funcionar al apretar Detener, y el servidor solo acepta conexiones de la red local
- el modo fiesta y los pedidos impiden que la compu se suspenda, pero ya no mantienen la pantalla encendida: se apaga sola
- nueva dependencia chica: segno, para dibujar el QR

Es una beta: la búsqueda de versiones originales funciona con reglas y puede fallar con algún tema, y todavía no hay forma de pedir desde Spotify.

## 0.12.0 · Llegó la fiesta · 1 de diciembre de 2026

Esta versión trae cinco cosas pensadas para dejarlo sonando solo en una fiesta.

- modo fiesta: un botón que bloquea todo (pausa, lista, volumen, configuración y cerrar la ventana) para que no se toque nada sin querer, y evita que la compu se suspenda; para salir hay que mantener el botón apretado 3 segundos
- grabar el set: el botón «Grabar» guarda lo que suena en un mp3 de 192 kbps dentro de la carpeta «Sets», con un archivo de texto que dice a qué minuto entra cada tema; también se puede grabar solo al apretar Iniciar
- normalización de volumen: cada canción se mide y se ajusta para que no haya saltos de volumen entre una y otra (se puede apagar en Configuración)
- tonalidades que combinan: el programa detecta la tonalidad de cada tema y, en bachata, cumbia, salsa y baladas, prefiere seguir con uno que combine; si dos chocan, los deja sonar juntos menos tiempo
- siete géneros nuevos (cumbia, cuarteto, salsa, reggaetón, hip hop y trap, pop, baladas) y tres mezclas nuevas: fundido suave, cambio rápido y entrada con filtro

Cosas chicas: reggaetón y perreo ahora son un género aparte del techengue, y el reconocimiento del género por el nombre de la carpeta es más preciso (por ejemplo "popular" ya no cuenta como pop).

## 0.11.0 · Siempre al día · 30 de noviembre de 2026

Mezclón ahora busca actualizaciones solo, y siempre te pregunta antes de instalar nada.

- al abrirlo mira si yt-dlp, NumPy, SciPy, sounddevice o imageio-ffmpeg tienen una versión estable nueva; si hay, pregunta "¿Actualizar ahora?" y se reinicia
- las librerías nuevas se prueban antes de usarlas; si algo falla, sigue con las que ya andaban
- también mira en Releases si hay un Mezclón más nuevo: lo baja, verifica su huella SHA-256 y lo instala al reiniciar
- las betas y pre-lanzamientos se ignoran
- en Configuración, bloque Actualizaciones: se apaga, se busca a mano y se ven las versiones
- `Mezclon.exe --selftest` hace una prueba rápida de que todo funciona

## 0.10.0 · Nace Mezclón · 29 de noviembre de 2026

El programa pasa a llamarse Mezclón, con logo propio y una licencia pensada para publicarlo: el código se puede leer y usar sin fines comerciales, pero no vender.

- nombre nuevo en la ventana, el ejecutable (Mezclon.exe) y la documentación
- logo, que también es el ícono del programa y de la ventana
- licencia PolyForm Noncommercial; el nombre y el logo quedan reservados (TRADEMARKS.md)
- build.bat arma además el zip de distribución y un archivo con su huella SHA-256 para verificar la descarga
- los datos pasan de ~/.dj_inteligente a ~/.mezclon; si existe la carpeta vieja se mueve sola, con configuración y descargas
- README, SECURITY, CONTRIBUTING, plantillas de issues y una guía para publicar en GitHub

## 0.9.0 · 29 de noviembre de 2026

Guardar la música pesaba más de lo necesario: se copiaba lo que bajaba yt-dlp tal cual, un .mp4 se guardaba con todo el video y lo recortado con SponsorBlock salía a unos 190 kbps.

- ahora se guarda solo el audio
- calidad a elegir: 128 kbps (por defecto, cerca de 1 MB por minuto), 192, 256 u original sin recomprimir
- si el archivo ya es audio y pesa igual o menos que lo pedido se copia sin tocarlo
- al terminar de guardar muestra cuánto pesó todo
- en Configuración, un botón para vaciar las descargas temporales de YouTube, con el tamaño que ocupan
- Configuración queda en tres pestañas: General, Guardado y Ecualizador general
- el número de versión aparece al pie de Configuración

## 0.8.0 · 29 de noviembre de 2026

Las mezclas duraban unos 8 segundos y se notaba el traspaso. Ahora los dos temas conviven bastante más, como en las mezclas largas de las plataformas de streaming.

- 32 beats por mezcla (unos 15 s a 128 BPM) en rock, bachata, techengue y general; 64 en electrónica (unos 30 s); la mezcla libre pasa a 12–20 s
- en temas cortos la mezcla se achica sola y nunca ocupa más del 40 % del tema
- crossover del EQ de 24 dB por octava (antes 12): al cortar los graves de un tema ya no queda bombo
- los graves se intercambian de golpe en el cambio de frase; medios y agudos conviven en el tramo central con el nivel compensado para que no suba
- ecualizador general en Configuración: 5 bandas (60 Hz a 12 kHz, ±12 dB), curva en vivo y preajustes; se guarda entre sesiones y actúa sobre todo lo que suena, por encima del EQ del DJ

## 0.7.0 · 28 de noviembre de 2026

Los botones estaban todos mezclados con las opciones. Se ordenó la ventana y las opciones que no hace falta tocar cada vez se movieron a una pantalla propia.

- Configuración se abre dentro de la misma ventana, no en una nueva
- ahí van orden inteligente, repetir lista, efectos de DJ, limpiar videoclips, carpeta de guardado y pantalla completa
- las opciones se guardan y se recuerdan al volver a abrir (~/.dj_inteligente/config.json)
- Eliminar, Guardar selección, Guardar todo y Limpiar lista pasan a la barra de la lista

## 0.6.0 · 28 de noviembre de 2026

Al importar varias carpetas o playlists es normal que se cuele el mismo tema dos veces. Ahora el programa se da cuenta.

- detecta repetidas al agregar: por id de YouTube, por archivo, por título (ignora cosas como Official Video, HD o números de pista) y, una vez analizadas, por el sonido, así que atrapa el mismo tema subido con otro nombre
- avisa abajo cuáles omitió
- el DJ no elige como siguiente un tema igual al que está sonando
- se pueden eliminar canciones de la lista (botón, tecla Supr o clic derecho), también la que suena o la que está en cola

## 0.5.0 · 27 de noviembre de 2026

Dos cosas de la interfaz, sin tocar el estilo que ya estaba.

- la ventana se adapta al tamaño: mesa, letras, botones y lista escalan en pantalla completa o en cualquier monitor
- F11 para pantalla completa, Esc para salir
- los medidores de cada plato muestran izquierda y derecha por separado en lugar de una sola barra

## 0.4.0 · 26 de noviembre de 2026

Hasta acá la única forma de frenar el set era Detener, que borraba todo y volvía a empezar.

- botón Pausar: congela el set y retoma exactamente en el mismo punto (Detener sigue reiniciando)
- Guardar selección y Guardar todo: bajan las canciones de YouTube a una carpeta para usarlas la próxima vez con Agregar carpeta, sin buscar los links de nuevo
- si SponsorBlock marcó partes sin música, la canción se guarda ya recortada

## 0.3.0 · 26 de noviembre de 2026

Probando rock y techno aparecieron dos problemas: cortes bruscos entre canciones y, a veces, silencio. Además los videoclips traían diálogos, escenas y aplausos pegados a la canción. Esta versión se dedica a eso.

- las mezclas ahora superponen los dos temas (EQ, cambio de graves, filtro); si los tempos no calzan pasa a una mezcla libre más larga en vez de forzar los beats
- si un tema se está por terminar sin mezcla planeada, el siguiente entra igual: no queda silencio
- se sacaron de los perfiles las técnicas que cortan en seco (corte, freno, backspin) y el roll del techengue, que se notaban forzadas
- echo out más corto y suave; riser e impacto pasan a venir apagados (la casilla Efectos de DJ los activa)
- limpieza de videoclips: recorta la intro hablada, las escenas y el final sin música buscando dónde la canción tiene beats estables
- en YouTube también usa las marcas de partes sin música de SponsorBlock
- no quita ruido de fondo que esté dentro de la propia canción

## 0.2.0 · 26 de noviembre de 2026

Con esta versión deja de sonar a fundido automático y empieza a parecerse a alguien tocando en una mesa. También entran las playlists de YouTube.

- links de playlist de YouTube: se separan en canciones sueltas y entran a la lista
- la ventana pasa a ser una mesa: dos platos que giran, perillas de EQ, crossfader y BPM de cada lado
- técnicas de transición nuevas: mezcla con EQ, cambio de graves, filtro con drop, roll, echo out, corte en el uno, freno de plato y backspin
- riser e impacto en los drops (se pueden apagar con la casilla Efectos de DJ)
- cada género elige sus técnicas con distinta frecuencia y nunca repite la misma dos veces seguidas

## 0.1.0 · 26 de noviembre de 2026

Primera versión que suena. Carga canciones, les saca el tempo y las mezcla una con otra alineando los beats, con un EQ de tres bandas que cambia según el género.

- entrada de archivos (mp3, mp4 y otros), carpetas completas y links de YouTube sueltos
- análisis de cada tema: BPM, grilla de beats, compás y energía
- elige la siguiente canción por tempo y energía, y el punto donde empezar la mezcla
- EQ automático por canción para que no suenen tan distintas entre sí
- perfiles de bachata, rock, electrónica, techengue y general; el género se deduce del nombre de la carpeta o se elige a mano
- ventana simple con lista de canciones, Iniciar, Detener y Mezclar ya
- build.bat para armar el ejecutable de Windows
