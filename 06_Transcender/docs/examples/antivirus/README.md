# Muestra manual de antivirus

`eicar_prueba.pdf` es un PDF A4 de una página, sin JavaScript, con la muestra inocua EICAR de 68 bytes como adjunto interno `eicar.com.txt`. No contiene malware. Está destinado a activar el antivirus: el equipo puede bloquearlo o ponerlo en cuarentena.

Fuente de la muestra: https://www.eicar.org/download-anti-malware-testfile/

Validado el 15/12/2026: MIME `application/pdf`, PDF renderizable, ClamAV real por streaming desde el backend: `FOUND / Eicar-Signature`. No se ha ejecutado la subida web ni comprobado su cuarentena en esta preparación.

SHA-256: `198f2dfdd176c468645c29018405fde5715a8e28cb7f6761d7aeb6e55b717060`.

Seguir [la sección de originales de las pruebas manuales](../../../doc_interna/consulta/pruebas/PRUEBAS_MANUALES.md#4-originales-subida-extracción-y-guardado) para probar la respuesta 422, cuarentena y ausencia de documento aceptado en el entorno reservado.
