# Auditoría de rendimiento · Mezclón 0.31.0

Revisión de Mezclón (PC), Mezclón Móvil y las páginas web de invitados/admin: procesador, gráfica, memoria, internet y código sobrante. Todo se midió antes y después con perfiladores (cProfile, importtime), pruebas de motor y capturas. Las mediciones de la interfaz se hicieron en un entorno de pruebas sin tarjeta gráfica (render por software), así que los **números absolutos son más altos que en una PC real; lo que vale es la comparación antes/después**.

## Qué se encontró y qué se hizo

| # | Hallazgo | Medición antes | Medición después | Acción |
|---|---|---|---|---|
| 1 | La mesa de DJ se redibujaba 25 veces por segundo (unos 330 elementos cada vez) aunque estuvieras en Inicio, Biblioteca o con la ventana minimizada | 1,9 s de procesador cada 10 s en reposo | 0,03 s cada 10 s | Se dibuja solo si se ve; en pausa o vacía casi no se redibuja |
| 2 | Con música sonando se recreaba todo en cada cuadro, incluso lo que no cambia (paneles, degradé, discos, etiquetas) | 1,84 s por 8 s de música | 0,72 s por 8 s (−61 %) | Capa fija dibujada una vez por tamaño; los textos se crean una vez y solo se actualizan si cambian (crear texto en Tk era lo más caro: 0,5 ms cada uno) |
| 3 | Portadas: el mismo video se bajaba de nuevo por cada tamaño (96×54, 104×58, 64×36, 150×84, 120×68…) y, sin internet, insistía sin parar | 36 intentos de conexión en 10 s con la red caída | 0 intentos (corte de 2 min tras 3 fallas); una sola descarga por video | Se guarda el original (`<id>_src.jpg`) y los tamaños salen de ahí |
| 4 | Las actualizaciones se buscaban en cada apertura: 6 consultas (GitHub + yt-dlp, numpy, scipy, sounddevice, imageio-ffmpeg en PyPI) | 6 consultas por apertura | máximo 6 consultas cada 12 h | Control de frecuencia con `last_check` |
| 5 | Páginas de invitados/admin: consulta cada 4 s / 2,5 s, también con el celular bloqueado, y redibujo completo aunque la respuesta fuera igual | consulta constante | pausa con pestaña oculta, no redibuja si es igual, espacia hasta 3× si no pasa nada | Pausa por visibilidad, comparación de respuesta y espaciado |
| 6 | Mezclón Móvil: cada cambio de tema reconstruía las listas de todas las pantallas; el visualizador despertaba 60 veces por segundo estuviera donde estuviera | 22 ms por cambio con 1500 canciones | ~0,05 ms | Solo se redibuja la pantalla visible; el visualizador duerme fuera de «Sonando»; filas con `content-visibility` |
| 7 | Código sobrante | `show_biblioteca` sin uso, importación `hashlib` sin uso | eliminados | Limpieza (el análisis con vulture y pyflakes no encontró más código muerto relevante) |
| 8 | Barra de abajo: columnas que recortaban «Modo fiesta» y el tiempo total | recortado | visible | Columnas con peso 1·4·1 y tiempo total fijo a la derecha |

## Lo que se midió y **no** hacía falta tocar

- **Motor de audio**: 2,5 % de un núcleo en reproducción normal y 5,4 % durante una mezcla (el presupuesto por bloque es de 23 ms y el peor bloque tardó 4 ms). No hay nada relevante que ganar sin arriesgar el sonido. El mayor costo interno es el filtrado de tres bandas (scipy `sosfilt`, ~45 % del tiempo del motor); se podría reescribir más adelante, pero el beneficio sería de décimas de punto de procesador.
- **Análisis de temas**: 1,45 s para un tema de 3,5 minutos, en hilos de baja prioridad. Bien.
- **Elegir el siguiente tema**: cálculo lineal por tema, despreciable incluso con bibliotecas de miles.
- **Arranque**: 1,04 s hasta la ventana, de los cuales ~0,75 s son importar scipy/numpy, que el motor necesita. Se podría adelantar parte con hilos pero el beneficio es chico; queda como idea.
- **Memoria**: 104 MB al abrir. Cada tema cargado ocupa ~74 MB (3,5 min en estéreo de 32 bits); hay dos cargados a la vez (el que suena y el siguiente). Pasarlos a 16 bits ahorraría la mitad pero cambia la precisión del audio, por eso **no se tocó**; recortar lo que está después del punto de salida ahorraría ~15 %.

## Ideas para más adelante

1. Reescribir el EQ de 3 bandas sin la capa de `sosfilt` de scipy (−1 % de procesador).
2. Guardar los temas analizados como 16 bits en memoria (−37 MB por tema) con prueba A/B de audio.
3. Pasar la mesa de DJ a un solo canvas con elementos persistentes (hoy se recrean los rectángulos y óvalos que cambian).
4. Compresión (gzip) y rutas diferenciales para `api/state` si alguien usa muchos celulares a la vez.

## Cómo se verificó
`tests/run_all.py` (autotest + 27 pruebas) sin fallas, capturas de la mesa antes/después (idénticas), perfiles de 8–10 s en cada pantalla y prueba de la app móvil en navegador con 1500 canciones.
