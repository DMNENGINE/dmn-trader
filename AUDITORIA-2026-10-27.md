# Auditoría DMN Trader · 27-oct-2026

Revisión del piloto real de GMGN en el PC (`C:\Users\yosoy\Projects\dmn-trader`) con los datos que el propio bot
lleva generando desde el 24-oct. El objetivo era dejarlo listo para redesplegar en la Pi y convertirlo en una
máquina de ganar. Lo segundo no se consigue con código: se consigue con una ventaja que los datos aún no muestran.
Lo primero sí está hecho, y por el camino aparecieron dos fallos que hacían que el bot **midiera mal** y **perdiera
dinero por una razón que no era el mercado**.

## Veredicto en una línea

El bot no pierde por las señales: pierde porque el **coste fijo por operación (renta de la cuenta del token + gas) es
el 16 % de un ticket de 0,01 SOL**, y porque la **medición de la sombra restaba un 10 % artificial** a cada muestra.
Las reglas, medidas bien, están en tablas (0 % bruto): ni ganan ni pierden antes de costes. Con 0,01 SOL por operación
es matemáticamente imposible ganar. Con 0,05–0,2 SOL y una regla con ventaja real, la infraestructura ya está lista.

## 1. La medición mentía (sesgo de −10 %)

En `observatorio_gmgn.completar()` la venta se cotizaba con `minimo_atomico` —la cantidad **después** de aplicar el
deslizamiento máximo del 10 %— y se comparaba con el importe entero. Resultado: cada muestra nacía con un −10 %
gratis, aunque el precio no se hubiera movido.

Con las 747 muestras completas del histórico:

| métrica | valor |
|---|---|
| media que reportaba el panel | **−12,73 %** |
| media corregida (vendiendo lo comprado) | **−3,03 %** |
| mediana corregida | **−0,35 %** |
| acierto corregido | **35,5 %** |

El `esperado/mínimo` medido es 1,1111 exacto en las 747 filas: era el 10 % del parámetro de slippage, no el mercado.
La corrección es lineal (aproximación), pero el orden de magnitud es indiscutible: el "todo pierde un 10 %" era un
artefacto. Los datos en crudo (`esperado_atomico`, `minimo_atomico`, `salida_cotizada_lamports`) permiten recalcular
cada fila sin volver a cotizar.

## 2. El coste que mata: la renta de la cuenta del token

Cada token nuevo crea una cuenta SPL que retiene renta. En esta wallet hay **1 cuenta vacía con 1.488.440 lamports
(0,00148844 SOL)** retenidos. Los dos recibos de entrada verificados muestran:

- compra de 0,01 SOL → delta real de la wallet **−0,0132 SOL** (−32 % solo en la entrada);
- compra de 0,01 SOL → delta **−0,0117 SOL**.

Con los recibos, el coste fijo estimado por ida y vuelta es **0,00160956 SOL** (gas 0,00005 + renta 0,00155956).
Sobre un ticket de 0,01 SOL eso es el **16,1 %**. La tabla:

| ticket SOL | coste fijo |
|---|---|
| 0,01 | 16,1 % |
| 0,02 | 8,0 % |
| 0,03 | 5,4 % |
| 0,05 | 3,2 % |
| 0,10 | 1,6 % |
| 0,20 | 0,8 % |

El saldo de la wallet lo confirma: **0,021454 → 0,017820 SOL (−16,9 %)** con solo dos operaciones reales y sin una
pérdida grande de mercado (DOPE +8,4 % bruto, STONK +0,5 % bruto, SPCX ≈ −0,4 %). La diferencia es coste fijo.

## 3. Ninguna regla tiene ventaja (ni con costes bajos)

Las 9 reglas manuales de la fábrica, evaluadas sobre 37.833 muestras y 32.962 vivas, con el modelo de costes a 6 %,
4 % y 2 %:

| regla | n vivo | media 6 % | media 4 % | media 2 % | t (6 %) |
|---|---|---|---|---|---|
| M1 Retroceso en tendencia | 192 | −6,79 | −4,79 | −2,79 | −6,31 |
| M2 Ruptura con volumen | 64 | −13,05 | −11,05 | −9,05 | −5,17 |
| M3 Smart money compra | 151 | −6,49 | −4,49 | −2,49 | −3,99 |
| M5 Rebote de sobreventa | 33 | −4,98 | −2,98 | −0,98 | −2,39 |
| M6 Recién graduada | 45 | −11,70 | −9,70 | −7,70 | −1,81 |
| M7 Tendencia + volumen + ATR | 354 | −6,35 | −4,35 | −2,35 | −17,40 |
| M8 Ruptura confirmada | 26 | −8,90 | −6,90 | −4,90 | −7,41 |
| M9 Retroceso con flujo | 42 | −7,92 | −5,92 | −3,92 | −1,82 |

Ni siquiera a 2 % de costes (ticket grande + renta recuperada) hay una regla positiva. La mejor, M5, se queda en
−0,98 %. Y en la sombra (precio real cotizado, sin TP/SL), las dos reglas con más muestra están exactamente en cero
bruto: **M3 −0,02 % de media y −0,24 % de mediana en 463 muestras; M7 −0,78 % y −0,24 % en 160**.

Conclusión: la ventaja no está en el retroceso de 5 minutos. No es un problema de parámetros; es que el patrón no
tiene prima. Meter dinero aquí es pagar costes por una moneda justa.

## 4. Lo que se ha cambiado

### Medición (`trader/observatorio_gmgn.py`)

- La sombra vende **la cantidad que la compra entrega** (`esperado_atomico`), no el mínimo con deslizamiento.
- Cada muestra guarda `resultado_cotizado_pct` (ejecutable), `resultado_minimo_pct` (peor caso), `coste_ejecucion_pct`
  y `metodo: "v2-cantidad-esperada"`.
- El informe separa v2 de las antiguas y añade `media_cotizada_pct_legacy_corregida_aprox` y `sombra_historica`
  (media, mediana y acierto corregidos de todo el histórico). Las filas viejas no se reescriben: se leen aparte.

### Entrada (`trader/mercado_gmgn.py`)

- La vuelta se cotiza con lo comprado y se calcula el **coste real de ida y vuelta** (comisión DEX + impacto).
- Se rechaza si supera `coste_max_ruta_pct` (8 % por defecto). Antes solo se miraba el suelo contra el freno total.
- El coste queda en la orden (`coste_ruta_pct`) para verlo en el panel.

### Frenos (`trader/piloto.py`)

- `coste_fijo()` estima gas + renta observada en los recibos y calcula el **ticket mínimo** para que el coste fijo no
  pase de `coste_fijo_max_pct` (5 % por defecto).
- Nueva puerta en `paso()`: si el ticket no llega, **no se compra** y el motivo dice cuánto subir. También bloquea
  APOLO, porque las peticiones se ejecutan en el mismo `paso()`.
- Nueva puerta de validación: con `fuente` distinta de `fabrica` y sin `permitir_sin_validacion`, no se opera. La
  fuente `perfiles` es un banco de pruebas, no una estrategia.
- Lectura cada 10 min de las cuentas de token (`rpc_lectura.cuentas_token`): cuántas hay vacías y cuánta renta
  retienen. Es solo lectura; cerrar una cuenta exige firmar y no lo hace el bot.

### Promoción (`trader/fabrica.py`)

- `stats()` devuelve desviación y **t de Student**. Para promover se exige `t ≥ 2` además de media ≥ 1,5 %, 30
  operaciones, 5 días y 3 tokens. Una media positiva con dispersión alta ya no basta.

### Panel (`web/app.js`)

- Línea de coste fijo, porcentaje del ticket y ticket mínimo; renta recuperable si la hay.
- Aviso ámbar si la fuente no tiene ventaja validada, con botón explícito para permitir pruebas (queda registrado en
  la config: `permitir_sin_validacion`).
- El observatorio muestra el histórico corregido en vez de la media sesgada.

### Pruebas

`tests/test_costes_reales.py` (10 casos) cubre: la sombra vende lo comprado, el informe no mezcla v1/v2, se rechaza
una ruta cara, se acepta una barata, el piloto se niega a operar por coste fijo, se niega por fuente sin validación,
el ticket mínimo sale del tope, las cuentas vacías suman renta, el mínimo viable solo se calcula con ida y vuelta
cerrada y la promoción exige t. Suite completa: **342 pruebas en verde** (antes 316).

## 5. Qué falta para que gane dinero (y qué no voy a fingir)

1. **Recuperar la renta**: cerrar la cuenta vacía devuelve 0,00148844 SOL. `gmgn-cli` no tiene comando para cerrar
   cuentas; hay que hacerlo con Phantom/Solflare ("cerrar cuenta") o `spl-token close`. Mientras no se cierre, cada
   token nuevo vuelve a retener ~0,0015–0,002 SOL.
2. **Tamaño viable**: 0,05 SOL por operación como mínimo (coste fijo 3,2 %), mejor 0,1 SOL (1,6 %; es el tope duro del
   panel: `poner_cfg` no deja pasar de 0,1). Con 0,0178 SOL en la wallet no se puede: hacen falta ~0,1 SOL libres
   (ticket + reserva + varios stops). Si se sube el ticket, hay que subir también `perdida_max_sol`: con 0,0322 SOL y
   un freno de 0,008, el primer stop del 20 % apaga el piloto. El panel muestra cuántos stops aguanta.
3. **Una ventaja real**: hoy no la hay. La fábrica debe encontrarla y demostrarla en vivo (30 operaciones, t ≥ 2, 5
   días, 3 tokens) antes de que el piloto toque dinero. Mientras `promovidas` esté vacío, la fuente `fabrica` no
   opera: es el comportamiento correcto, no un fallo.
4. **No usar `perfiles` con dinero real.** Es una prueba de filtros, sin validación. El botón de permiso existe para
   que la decisión sea consciente, no para saltarse el freno.
5. **Si se quiere investigar de verdad**, los datos dicen dónde mirar: horizontes más largos (el ruido de 5 min se
   come cualquier prima), activos con liquidez real (SOL/BTC) donde el coste fijo es despreciable, o copy-trade de
   wallets con historial verificable —no señales de retroceso en memes de 100k$.
6. **No bajar el listón de costes para que algo pase.** A 0,05 SOL el 6 % simulado es realista; a 0,2 SOL sobra. Si
   se baja el 6 % sin subir el ticket, se está maquillando el resultado, no mejorándolo.

## 6. Verificación

```powershell
cd C:\Users\yosoy\Projects\dmn-trader
python -m pytest -q                      # 342 en verde
python -c "from trader import piloto as P; print(P.coste_fijo())"
python -c "from trader import observatorio_gmgn as O; print(O.historia())"
```

En el panel, pestaña **Real → Seguridad**, debe aparecer el coste fijo, el ticket mínimo y el aviso de fuente.

## 7. Despliegue en la Pi

El código no tiene rutas de Windows ni dependencias nuevas. Para la Pi:

```bash
cd /home/dmn/dmn-trader
git pull            # o copiar el árbol
sudo systemctl restart dmn-trader
curl -s localhost:8777/api/salud
```

La configuración del piloto vive en `datos/trader.db` (tabla `ajustes`), no en el código: al copiar el repo no se
sobrescribe. Si se copia también `datos/trader.db`, se lleva el histórico y la config actual (piloto apagado,
`fuente: perfiles`, 0,01 SOL). Con el código nuevo, ese estado **no operará** hasta subir el ticket y elegir fuente:
es lo esperado.

## 8. Instrumentación añadida después (misma tarde)

Cuatro piezas para que el bot deje de decidir a ciegas:

1. **Contrafactual de filtros** (`trader/contrafactual.py`). Cada veto de APOLO y cada rechazo del filtro guarda token,
   precio y hora. A los 30/60/120 min se resuelve con la foto de 10 min (`fab_muestras`) o con el precio actual, y se
   calcula el retorno. El informe da, por filtro: n, media, mediana, % que sube, % que cae más de 10 %, % que sube más
   de 20 % y un veredicto (`util` / `contraproducente` / `sin_concluir`). Un filtro que veta y lo vetado cae suma; si
   veta y lo vetado sube, cuesta dinero. Antes, en modo `perfiles`, los vetos ni se guardaban.
2. **Trayectoria en la sombra.** Al cerrar una muestra se reconstruye el camino con las fotos de 10 min ya guardadas
   (coste cero) y se evalúa la política TP/SL real: `resultado_tp_sl_pct`, `salida_tp_sl`, MFE/MAE. El informe compara
   TP/SL contra aguantar en el mismo subconjunto de muestras. Limitación: 10 min de resolución no ve el máximo
   intra-vela, así que subestima toques de TP y de SL por igual.
3. **Régimen de mercado.** `fabrica.foto()` guarda cada 10 min la mediana del cambio 1 h y la amplitud (breadth) del
   ranking; la sombra etiqueta cada señal con ese régimen y el histórico agrupa por `risk_on` / `mixto` / `risk_off`.
   Sin esto no se distingue una regla de un día de apetito por el riesgo.
4. **Coste medido por operación.** `contabilidad_gmgn.resumen()` añade deslizamiento (tokens recibidos / declarados),
   gas y renta; `costes()` agrega medias. Ya no hay que suponer: se mide.

### Primeros números con el método corregido (182 muestras del 27-oct)

| regla | n | media | mediana | acierto |
|---|---|---|---|---|
| M6 Recién graduada con fuerza | 22 | +28,63 % | +26,46 % | 72,7 % |
| M3 Smart money compra | 93 | −0,97 % | +0,45 % | 58,1 % |
| M7 Tendencia + volumen + ATR | 53 | −0,10 % | −0,02 % | 41,5 % |
| M9 Retroceso con flujo | 10 | −23,21 % | −24,20 % | 10,0 % |

M6 es el primer candidato serio: con la medición sesgada parecía −30 %; corregida, da mediana +26,5 % y 73 % de
acierto. **No es una promoción**: 22 muestras, todas de hoy, sin régimen etiquetado todavía. Puede ser una regla o
puede ser un día de risk-on; exactamente lo que el punto 3 va a separar.

Deslizamiento medido en las dos entradas reales: **0,000 %** (llenaron justo lo cotizado). Gas 0,000015 SOL; renta
0,00148844 y 0,00155956 SOL. A este tamaño el coste no es el slippage: es la renta.

## 9. Renta: el ejecutor está hecho, la firma no está en el PC

Cerrar cuentas de token exige firmar una transacción `CloseAccount` con la clave de la wallet. En este PC **no está
esa clave**: `GMGN_PRIVATE_KEY` (en `~/.config/gmgn/.env`) es la clave Ed25519 de autenticación de la API, y los swaps
los firma GMGN en su servidor. La wallet es de GMGN y el PC solo manda la orden. Por eso no puedo automatizarlo hoy
sin que exportes la clave.

Lo que sí queda hecho y probado (`trader/renta.py`):

- **Detecta** las cuentas vacías y su renta. En vivo ahora: **1 cuenta (USDC vacía) con 0,00148844 SOL**.
- **Firma y envía** si existe `DMN_SOLANA_KEY` (JSON de 64 bytes, base58 o PEM), con estas salvaguardas: solo cuentas
  vacías, solo del dueño, la clave tiene que corresponder a la wallet (si no, aborta), lotes de hasta 8 cuentas, una
  sola firma por lote, confirmación por `getSignatureStatuses`, y registro en `renta_cierres`. Nunca imprime ni
  registra la clave.
- **Sin clave no hace nada**: `SinClave` con instrucciones. El modo por defecto es plan (sin `--cerrar --si`).
- **Piloto**: flag `cerrar_cuentas` (apagado por defecto). Si se enciende y hay `DMN_SOLANA_KEY`, tras quedar plano
  reclama la renta como mucho una vez por hora.
- **Panel**: muestra la renta recuperable, cuántas cuentas hay y el comando exacto.

Cómo usarlo:

```powershell
# opción A: exportar la clave a un archivo FUERA del repo (permisos solo para tu usuario)
setx DMN_SOLANA_KEY "C:\ruta\segura\wallet.json"      # o variable de sesión
python -m trader.renta <DIRECCION_DE_TU_CARTERA>                 # plan
python -m trader.renta <DIRECCION_DE_TU_CARTERA> --cerrar --si   # firma y envía
```

```powershell
# opción B: sin exportar nada, desde el móvil
# Phantom/Solflare → cuenta → cerrar cuenta (devuelve la renta a la wallet)
```

**Aviso de seguridad**: una clave en disco es control total de la wallet. Si la exportas, que sea a una carpeta fuera
del repo, con permisos restringidos, y mejor en una wallet caliente con fondos limitados —nunca la principal—. El
bot no la necesita para operar: GMGN firma los swaps. Solo la necesita para cerrar cuentas, y eso puede hacerse a
mano una vez al día.

Pruebas: `tests/test_renta.py` (7 casos) cubre detección, rechazo sin clave, rechazo de clave ajena, estructura de la
transacción `CloseAccount`, ida y vuelta base58, envío con una sola firma y el hook del piloto. Suite: **348 en verde**.

## 10. Modo aprendizaje en vivo (27-oct, 16:06)

Con autorización explícita para arriesgar el capital actual (0,017819589 SOL), se activó el sobre:

- ticket 0,01 SOL; reserva 0,005; pérdida máxima = todo el capital; **tope 2 operaciones**; coste fijo aceptado hasta
  el 20 % (el real es 16,1 %, así que se acepta a sabiendas); fuente `perfiles` con permiso explícito.
- Supervisor cada 30 s: apaga al llegar al tope, a la pérdida máxima o si el saldo no cubre otra entrada. Al pausar
  **vuelve al modo estricto** (`permitir_sin_validacion=False`, `coste_fijo_max_pct=5`).
- Primer escaneo: 9 candidatos, **9 vetos de APOLO, 0 compras**. Los vetos ya se están puntuando en
  `gmgn_contrafactual` (30/60/120 min). Si APOLO sigue vetando, el experimento costará 0 SOL; también es un resultado.

Esto es una prueba de tubería con dinero real, no una apuesta a que gane: a 0,01 SOL el coste fijo se come el 16 %.
La pieza que falta para el fondo autónomo es la escalera (shadow → papel → exploración → explotación) y el asignador;
el sobre y el supervisor ya están.

## 11. Skill completo: cartera, entrenador y `autotrading` (27-oct, 16:45)

- **Cartera** (`trader/cartera.py`): escalera `shadow → exploración → explotación → retirada`. Sube con n≥30, t≥2,
  mediana ≥ +1 % y ≥1 régimen; para explotación exige ≥5 operaciones vivas positivas y ≥2 regímenes; baja sola con
  vivo negativo o decadencia. El asignador elige la de mejor cota inferior (`media − 1,96·sd/√n`) y fija el ticket
  (mínimo 0,0322 SOL). Se usa con `fuente: "cartera"`; no se activa sola.
- **Entrenador** (`trader/entrenador.py`): cada 10 min, si el bot está plano, vigila que fábrica y laboratorio sigan
  vivos, cuenta las candidatas del salón y solo empuja una evolución si la fábrica lleva 2 h parada (nunca al
  arrancar). En vivo: **20 candidatas, 20 en el salón**.
- **La sombra ya rota las candidatas del salón** además de las manuales: las estrategias generadas reciben cohorte
  prospectiva y pueden subir la escalera. Ese es el círculo de autoentrenamiento.
- **APOLO `autotrading`**: `estado`, `configurar` (exige `confirmar: "ACTIVO DINERO REAL"`), `pausar`,
  `detener_todo`. No elige tokens ni firma: fija el sobre y el piloto opera dentro. El paquete se re-firmó
  (`FIRMA.json`, 115 archivos).

Estado en vivo: M6 sigue en `shadow` (n=26, mediana +20,8 %, t=2,1, **regímenes=0**: sus muestras son de antes del
etiquetado). En cuanto complete una muestra nueva con régimen pasará a `exploración`; con 0,0178 SOL la cartera dirá
«capital insuficiente» hasta que haya ≥0,0372 SOL. El experimento de aprendizaje sigue aparte (0/2 operaciones, APOLO
vetando).

## 12. Arranque automático (28-oct)

Síntoma: tras reiniciar el PC, APOLO arrancaba (está en `HKCU\...\Run`) pero la pestaña Trading quedaba en
«esperando». Causa: el plugin usa **motor externo** (`http://127.0.0.1:8777`) y nadie arrancaba ese motor al iniciar
sesión; `servidor-pc.bat` solo se ejecutaba a mano.

Solución: `arranque-pc.ps1` + acceso directo `DMN Trader.lnk` en la carpeta Inicio
(`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`). El script comprueba el puerto cada 30 s, arranca
`pythonw -m trader.servidor` con las variables de la central y relanza el motor si se cae. `Register-ScheduledTask`
daba «Acceso denegado» (requiere administrador), así que se usó el arranque de usuario, que no lo necesita.

Verificado: el motor quedó escuchando en 8777 y el `destino.json` del plugin pasó a `http://127.0.0.1:8777` a los
10 s. Log: `datos/arranque.log`. El plugin instalado se actualizó con el árbol firmado; la herramienta `autotrading`
aparece al reiniciar APOLO (el motor no hace falta reiniciarlo).
