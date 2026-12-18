# Auditoría de informes de CPS

Como parte de mi trabajo en la Alcaldía Distrital de Barrancabermeja, participé en una auditoría de informes de actividades, cuentas de cobro y sus soportes. El propósito era verificar si lo reportado por los contratistas coincidía con la documentación disponible, detectar inconsistencias y dejar evidencia para evaluar el cumplimiento de las obligaciones contractuales y de las normas aplicables.

## Alcance del trabajo

Recibimos **18.091 archivos**. Al descomprimir y organizar el material, el inventario de trabajo llegó a **42.665 archivos**, entre PDF, documentos de Word, hojas de cálculo, fotografías y videos. A esa escala, uno de los retos fue poder volver del resultado de una búsqueda al archivo y al folio que lo respaldaban. Para eso organicé el inventario y el procesamiento por lotes, separando los documentos revisados de los que tenían limitaciones de lectura o no estaban completos.

## Cómo hice la revisión

Empecé por organizar los archivos y cruzarlos con los registros de SECOP II. En algunos casos, el nombre de la carpeta no coincidía con el número de contrato que figuraba dentro del documento. Por eso usé el contenido del archivo, y no solo su ubicación, para relacionarlo con el expediente correspondiente.

Después extraje el texto de los documentos y usé reconocimiento óptico de caracteres (OCR) en los escaneos. Combiné las búsquedas de texto con la revisión de imágenes y el cotejo de los folios originales. Cuando aparecía una posible inconsistencia, volvía al soporte para verificar el contexto. Si la copia estaba incompleta o no era legible, lo dejaba registrado como una limitación, no como un documento revisado sin observaciones.

## Qué conservé en el repositorio

1. En `notebooks/` están los cuadernos de inventario, conciliación y análisis por contrato y periodo.
2. En `piloto_cps/` están los scripts de preparación de archivos, extracción de texto y OCR.
3. En `funciones/` están las utilidades de normalización y validación.

Este repositorio conserva el código y los cuadernos del proyecto. No incluye los expedientes, las imágenes, las bases de trabajo ni los resultados individuales de la auditoría. Por eso permite consultar cómo hice la revisión, pero no repetirla sobre el material original.
