# Criterios de aceptación de los requisitos *Must* (Given/When/Then)

Cada escenario es la base de al menos un caso de prueba; el vínculo vive en [traceability.csv](traceability.csv). Los umbrales numéricos citan [quality-attributes.md](quality-attributes.md).

## NF-01 — Servidor local (seguridad)
- **Dado** el servidor en marcha, **cuando** llega una petición a una ruta distinta de `/health` sin `Authorization: Bearer`, **entonces** responde 401 `application/problem+json` y no ejecuta nada.
- **Dado** un token válido, **cuando** el `Host` no es `127.0.0.1`, `localhost` o `[::1]`, **entonces** responde 401 (defensa contra *DNS rebinding*).
- **Dado** un token válido, **cuando** la petición trae un `Origin` distinto del propio servidor, **entonces** responde 401 y no emite cabeceras CORS permisivas.
- **Dado** que el servidor arranca, **entonces** escucha solo en `127.0.0.1` y el token se genera en cada arranque sin escribirse en disco.

## F-01 — Importar medios
- **Dado** un vídeo válido, **cuando** se importa, **entonces** aparece en la biblioteca con duración, códecs, resolución y huella `sha256` correctos respecto a `ffprobe`.
- **Dado** un archivo corrupto o de un formato no soportado, **cuando** se importa, **entonces** responde 422 con causa legible y el servidor sigue operativo.
- **Dado** una ruta con `..`, enlace simbólico fuera de lo permitido o dispositivo especial, **cuando** se importa, **entonces** se rechaza.

## F-02 — Proyecto
- **Dado** un proyecto con medios y ediciones, **cuando** se guarda y se reabre, **entonces** el estado es idéntico (comparación estructural de `project.json` y `project.otio`).
- **Dado** una secuencia cualquiera de comandos, **cuando** se deshace todo, **entonces** el estado vuelve al inicial (prueba de propiedad).
- **Dado** un `project.json` de una versión anterior, **cuando** se abre, **entonces** se migra con una función probada y se conserva una copia de seguridad.
- **Dado** una caída del proceso, **cuando** se reabre, **entonces** se recuperan los cambios hasta 30 s antes (NF-05).

## F-03 — Timeline y edición
- **Dado** un timeline, **cuando** se corta, mueve, recorta o hace *ripple*, **entonces** el resultado coincide con el estado esperado y la operación es reversible.
- **Dado** una operación que produciría solapes o duraciones negativas, **entonces** se rechaza sin mutar el estado.

## F-04 — Previsualización
- **Dado** un clip con audio y vídeo, **cuando** se reproduce, **entonces** el desfase A/V medido es ≤ 1 fotograma.
- **Dado** una posición de reproducción, **cuando** se salta (*seek*), **entonces** el fotograma mostrado corresponde al tiempo pedido ± 1 fotograma.

## F-06 — Exportación
- **Dado** un proyecto, **cuando** se exporta a MP4 H.264, **entonces** `ffprobe` confirma duración (± 1 fotograma), códecs y sincronía.
- **Dado** una exportación en curso, **cuando** el usuario cancela, **entonces** el proceso termina, se limpian temporales y la app sigue usable.
- **Dado** el mismo proyecto y la misma versión, **entonces** el plan de render (filtergraph) es idéntico (determinismo).

## F-07 — Transiciones, efectos y keyframes
- **Dado** un efecto con parámetros, **cuando** se aplica, **entonces** existe esquema validado, prueba del filtergraph generado y prueba de imagen contra referencia.
- **Dado** keyframes con curva Bézier, **cuando** se evalúan en `t`, **entonces** el valor coincide con la referencia analítica.

## F-09 — Corrección de color
- **Dado** una LUT `.cube` válida, **cuando** se aplica a una imagen de prueba, **entonces** el SSIM frente a la referencia es ≥ el umbral registrado.
- **Dado** una LUT malformada, **entonces** se rechaza con error legible.

## F-11 — Audio
- **Dado** un mix, **cuando** se normaliza a un objetivo (p. ej. −14 LUFS), **entonces** el LUFS integrado final está dentro de ±0,5 LU.
- **Dado** voz y música, **cuando** se activa el *ducking*, **entonces** la música baja al menos el valor configurado durante la voz.

## F-12 — Títulos y subtítulos
- **Dado** un archivo de subtítulos y un estilo, **cuando** se queman en el vídeo, **entonces** el fotograma resultante coincide con la referencia (SSIM ≥ umbral).

## F-13 — Transcripción
- **Dado** el conjunto de audio de prueba, **cuando** se transcribe en local, **entonces** el WER es ≤ el umbral registrado y no se realiza ninguna llamada de red.

## F-14 — Quitar silencios
- **Dado** un audio con silencios, **cuando** se propone el recorte, **entonces** los cortes caen en el punto más silencioso y la propuesta es revisable antes de aplicarse.

## F-15 — Auto-edición con IA
- **Dado** una propuesta de IA, **cuando** el usuario no la aprueba, **entonces** el proyecto no cambia.
- **Dado** una propuesta aprobada, **cuando** se aplica, **entonces** es una sola transacción que se deshace con un único paso.
