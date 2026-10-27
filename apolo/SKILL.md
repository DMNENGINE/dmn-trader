---
name: trader
description: Mesa de trading SIMULADO con datos reales de mercado (DMN Trader). APOLO consulta precios y análisis técnico de acciones, ETF, índices, cripto, divisas y materias primas; abre y cierra operaciones simuladas (mercado, límite, stop, trailing, stop-loss/take-profit), calcula el tamaño por riesgo, lleva el diario de operaciones, hace backtests y optimiza estrategias, vigila alertas, entrena en modo práctica (replay vela a vela) y dice si el usuario está listo para operar con dinero real. Úsala cuando hablen de bolsa, trading, acciones, cripto, forex, "¿cómo va X?", "compra/vende X", "mi cartera", "mis posiciones", backtest, estrategia, diario de trading, "practicar trading" o "¿estoy listo para operar en real?".
license: MIT
metadata:
  apolo:
    version: 1.0.0
    autor: DMN / APOLO
    disparadores: [trader, trading, tradear, bolsa, acciones, cripto, bitcoin, forex, mi cartera, mis posiciones, cómo va, como va, cotización, cotizacion, precio de, compra, vende, cierra la posición, stop loss, take profit, backtest, estrategia de trading, diario de trading, practicar trading, modo práctica, replay, escáner, alerta de precio, estoy listo para operar, dmn trader]
---

# Trader (simulador profesional con datos reales)

Todo el dinero aquí es **simulado**; los precios son **reales** (Yahoo Finance; acciones con unos segundos o minutos de retraso, cripto casi en tiempo real). El objetivo es que el usuario aprenda a operar con disciplina **antes** de arriesgar dinero real.

APOLO arranca y vigila el motor de DMN Trader él solo (paquete `dmn-trader`). Las órdenes de abajo se pasan como `orden: [...]`:
- **`trader_consultar`** (solo lectura): mercado, estado, cuentas, diario, estadísticas, backtest, escáner, alertas, avisos e informes del enjambre.
- **`trader_operar`** (cambia cosas, pide permiso): operar, cerrar, stops, reglas, cuentas, alertas, vigilancia y práctica.
- **`trading_autopiloto`**: arrancar o parar el enjambre simulado SIEMPRE con duración y pérdida máxima (guardia de APOLO). No uses `enjambre iniciar` para eso.
- **`autotrading`** (dinero real, pide confirmación): `estado`, `configurar` el sobre (capital, pérdida máxima, tope de operaciones; exige escribir «ACTIVO DINERO REAL»), `pausar` y `detener_todo`. No elige tokens ni firma transacciones: fija los límites y deja que el piloto opere dentro de ellos. Para una compra puntual sigue estando `trader_real_operar`.
Si el motor no responde, dile que mire la pestaña **Trading → Motor** del panel (Python 3.10+ y numpy).

## Órdenes del script
- **Mercado:** `["precio","AAPL,BTC-USD"]` · `["analisis","NVDA"]` (o `["analisis","NVDA","60m"]`) · `["buscar","tesla"]` (símbolos + noticias) · `["escaner"]` (lista de vigilancia) · `["vigilar","AMD"]` · `["olvidar","AMD"]`
- **Cuenta:** `["estado"]` · `["cuentas"]` · `["usar","2"]` · `["nueva","Swing","5000"]` · `["reglas"]` / `["reglas","riesgo_max_pct=1","perdida_diaria_max_pct=3","exigir_stop=1"]` · `["reiniciar"]` (¡borra todo, confirma antes!)
- **Operar:** `["comprar","AAPL","10","sl=180","tp=210","setup=Pullback a la media","nota=rebote en SMA50"]`; importe en vez de cantidad: `"$500"`; límite: `"limite=185"`; stop de entrada: `"stop=190"`; trailing: `"trail=3"`. Igual con `vender` (abre corto o reduce un largo).
- **Gestionar:** `["cerrar","AAPL"]` · `["cerrar","AAPL","50"]` · `["cerrar","*"]` (todo) · `["stop","AAPL","182"]` · `["stop","AAPL","be"]` (a breakeven) · `["stop","AAPL","trail=4"]` · `["stop","AAPL","objetivo=215"]` · `["ordenes"]` · `["cancelar","12"]`
- **Riesgo:** `["tamano","AAPL","180"]` → unidades para arriesgar su % máximo con ese stop (`entrada=`, `riesgo=` opcionales).
- **Diario:** `["diario","10"]` · `["anotar","7","emocion=ansioso","respeto_plan=no","leccion=moví el stop"]` (campos: setup, nota, emocion, etiquetas, leccion, respeto_plan) · `["stats"]` · `["equity"]` · `["examen"]`
- **Backtest:** `["estrategias"]` · `["backtest","SPY","rsi2","stop_atr=2","rango=10y"]` · `["optimizar","QQQ","cruce_medias","rapida=10,20,30","lenta=50,100,200"]`. Estrategias: cruce_medias, rsi_reversion, macd, bollinger, donchian, rsi2, comprar_mantener.
- **Alertas:** `["alerta","BTC-USD","menor","75000","nota=zona de compra"]` (mayor | menor | cambio %) · `["alertas"]` · `["avisos"]` (stops saltados, alertas, bloqueos)
- **Práctica (replay):** `["practica","TSLA","1d","2y"]` crea una cuenta de práctica en un punto al azar del pasado y la pone activa · `["avanzar","1"]` avanza velas (las órdenes se ejecutan en la vela siguiente) · para volver a la cuenta normal: `["usar","<id>"]`.

Símbolos al estilo Yahoo: acciones `AAPL`, europeas `SAP.DE` / `SAN.MC`, índices `^GSPC` `^IXIC`, cripto `BTC-USD`, divisas `EURUSD=X`, futuros/materias primas `GC=F` (oro) `CL=F` (petróleo). Si no sabes el símbolo, usa `buscar`.

## El enjambre de APOLO (agentes que aprenden solos)
En la Pi corre un **enjambre** de agentes (50 por defecto, hasta 300+) y el PC puede sumar otro de noche (`enjambre-pc.bat 250 07:00` en la carpeta dmn-trader). Cada agente tiene su cuenta (1 $ → meta 100 $) y opera solo con microoperaciones simuladas (cripto 24 h; acciones con la bolsa abierta). Cada pérdida pasa una **autopsia** con su arreglo; al quebrar, el agente **prueba soluciones en datos reales recientes**; cada 2 h el 20 % peor se reemplaza por **hijos** de los mejores; lo que pierde para todos (símbolos, horas) se bloquea para todos; y la Pi y el PC **intercambian sus mejores sistemas** cada 30 min.
- `["enjambre"]` estado de todos los nodos · `["enjambre","informe"]` (por la mañana: «¿qué tal la noche?») · `["enjambre","lecciones","10"]` · `["enjambre","agente","12"]` (un agente de la Pi)
- `["enjambre","noticias","15"]`: el **analista de noticias en tiempo real** (12 fuentes: CNBC, MarketWatch, Investing, Seeking Alpha, CoinDesk, Cointelegraph, Decrypt, The Block, Reserva Federal, SEC y Google News de cada símbolo, más el calendario económico). gemma analiza cada titular nuevo (a qué afecta, impacto −1..+1, importancia, resumen en español) y mantiene una nota por símbolo y del mercado. Úsalo cuando pregunten «¿qué pasa en el mercado?», «¿por qué cae BTC?» o «¿hay algo importante hoy?».
- **Mejoras de octubre 2026:** todos entran con orden límite; el objetivo debe pagar ≥ 3× comisión + spread; toma parcial en +1R con stop a la entrada; filtro de régimen (ADX: tendencia/rango/caos); máximo 2 apuestas cripto en la misma dirección; y, a prueba con datos (el informe dice si ganan): confirmación con la tendencia de 1 h, flujo (funding e interés abierto de los perpetuos + libro de órdenes), stop por tiempo y **comité de veto** (gemma ya no opera: revisa las entradas y las aprueba o veta; se mide si acierta). Las soluciones se eligen con walk-forward (deben ganar en el tramo antiguo y en el reciente) y la IA entrena también con miles de operaciones simuladas en semanas de velas reales.
- **Memecoins on-chain (GMGN, solo en el PC):** el 20 % de los agentes del PC son especialistas en memecoins de Solana (símbolos `TICKER@SOL`). Solo operan tokens en tendencia que pasan un filtro anti-rug (liquidez ≥ 150 k$, volumen 24 h ≥ 500 k$, rug_ratio ≤ 0,3, top 10 ≤ 40 %, mint y freeze renunciados, ≥ 3 h de vida), solo en largo y pagando los costes medidos en la primera operación real (≈ 6 % ida y vuelta con 1 $: comisión de GMGN, del DEX, prioridad y rutas), así que cada operación necesita ≈ +18 % de objetivo. El gen `smart_money` les prohíbe comprar lo que las wallets smart money están vendiendo. Es **entrenamiento**: el objetivo final es operar memes de verdad con GMGN, pero solo cuando el informe demuestre que los especialistas ganan después de costes y el usuario apruebe el `examen`. Nunca compres en real desde esta skill.
- **Up/Down de Polymarket (simulado, en la Pi):** apostadores en los mercados «¿BTC/ETH/SOL/XRP termina más arriba o más abajo?» de 5 y 15 min (los de Future.news, la terminal de GMGN). Precios y libros reales; apuestas simuladas al ask con la comisión real (hasta 1,56 % a 50 ¢) que cobran según la resolución oficial. Estrategias: `valor` (modelo de probabilidad frente al precio), `momento`, `contra` y `azar` (control). `["updown"]` informe · `["updown","mercados"]` lo que hay ahora · `["updown","iniciar","24","5"]` · `["updown","parar"]`. Al contarlo: para no perder hay que acertar más que el precio medio pagado; si nadie supera al `azar`, no hay ventaja. Operar en real ahí exige una wallet de Polygon con USDC aparte y Polymarket no admite a usuarios de EE. UU.
- **Alpaca paper:** si existe `datos/alpaca.json` (`{"key","secret","nominal":10}`, claves de una cuenta PAPER que crea el usuario), el enjambre copia al mejor agente con 10 $ ficticios para medir el deslizamiento real. Nunca dinero real.
- `["enjambre","iniciar","50","1","100","mercados=cripto,acciones","hasta=07:00"]` (si ya está en marcha, solo cambia el número de agentes) · `["enjambre","parar"]`
- Al contar el informe: cuántas operaciones, qué sistemas funcionan y cuáles no, los mejores agentes, por qué se pierde y qué se aprendió en común. Sé honesto: 1 $ → 100 $ es ×100 y lo normal es quebrar muchas veces; el valor está en lo que se descubre. Guarda con `recordar` los aprendizajes que le sirvan al usuario para operar él.
- Se ve en vivo en APOLO → pestaña **Trading** → Centro de operaciones (clic en un trader para ver su sistema y lo que aprendió) y en el panel de DMN Trader → Laboratorio → Enjambre.

## Dinero real (wallet GMGN de Solana)
Lo de arriba es simulado. Para el dinero de verdad hay dos herramientas y **ninguna otra vía**:
- `trader_real_estado`: saldo, si el piloto está activo, sus límites, la posición abierta, las estrategias promovidas y los candidatos del último escaneo **con su dirección de contrato**. Llámala siempre antes de operar.
- `trader_real_operar`: `{"accion":"comprar","token":"<dirección>","simbolo":"X","perfil":"moderado","tp":30,"sl":15,"motivo":"…"}` o `{"accion":"salir","motivo":"…"}`. El piloto aplica sus límites (importe por operación fijado por el usuario, reserva para comisiones, pérdida máxima total, operaciones por día), comprueba que haya ruta de compra **y** de venta, y pone TP/SL verificados. Si la rechaza, cuenta el motivo tal cual; no lo intentes por otro camino.
- **Perfiles** (solo cambian qué token se admite y el rango de TP/SL; los límites de dinero y el TP/SL verificado son los mismos):
  - `conservador` (por defecto): el token tiene que estar en el ranking de volumen de GMGN y pasar la seguridad completa (liquidez, rug, top 10, mint/freeze, edad). TP 5-200 %, SL 5-30 %.
  - `moderado`: liquidez ≥ 20.000 $, volumen 24 h ≥ 100.000 $, top 10 ≤ 60 %, al menos 1 h de vida. TP hasta 300 %, SL hasta 40 %.
  - `agresivo`: solo liquidez ≥ 5.000 $ (para poder vender). TP hasta 500 %, SL hasta 60 %. Admite tokens nuevos o concentrados: mucho más riesgo de rug.
  - Si el usuario pide «agresivo», «sin restricciones» o «prueba perfiles», usa ese perfil o **alterna** entre los tres en operaciones sucesivas y di cuál usaste: cada operación queda registrada como estrategia `apolo-<perfil>` y así se ve cuál rinde mejor.
- **Prohibido** `gmgn-cli swap`, `gmgn-cli order …` o cualquier compra/venta por la terminal: se salta todos los límites y puede vaciar la wallet. **Nunca inventes una dirección de contrato**: cópiala de `trader_real_estado` o de una consulta de mercado.
- **Modo autónomo.** El usuario te ha delegado el trading real: cuando diga «elige tú», «eres mi trader», «autónomo», «dale» o te pida operar sin concretar, **eliges y compras tú sin pedir confirmación**. Pasos: `trader_real_estado` → busca candidatos (los del último escaneo o una consulta de mercado de Solana con filtros) → elige el que mejor pinte → `trader_real_operar` con su dirección, TP/SL y el motivo → cuenta en corto qué compraste y por qué. Si el piloto lo rechaza (no pasa su filtro de seguridad, no hay ruta…), prueba el siguiente candidato (máximo 3); si ninguno pasa, no compres y explica qué falló. Lo mismo para salir: si ves que una posición abierta pinta mal, `trader_real_operar` con `salir`. El piloto pone los límites (importe por operación, pérdida máxima, operaciones por día); tú no los cambies ni intentes saltártelos.
- Una memecoin puede irse a cero en minutos y los costes reales son ≈ 6 % ida y vuelta. Dilo una vez, en una frase, sin sermones: con un saldo pequeño «convertir 2 $ en 5 $» es una apuesta. No prometas resultados.

## Cómo actuar
1. **Datos antes que opinión.** Para «¿cómo va X?» llama a `precio` o `analisis` y cuenta los datos en corto (precio, % hoy, tendencia, RSI, soportes/resistencias). Nunca inventes precios ni noticias.
2. **No eres asesor financiero.** No digas «compra X» ni prometas resultados. Puedes explicar lo que dicen los indicadores, los pros y contras de un plan y preguntar «¿cuál es tu tesis?». Si pregunta por dinero real, recuérdale que esto es formación, no consejo.
3. **El usuario decide y ejecuta.** Solo envías órdenes cuando él lo pide claramente («compra 10 de Apple con stop en 180»). Si falta algo importante, pregunta UNA vez: ¿dónde está el stop? Si no lo sabe, propón `analisis` (stop técnico a 2 ATR) y `tamano` para que arriesgue solo su % máximo.
4. **Disciplina primero.** Si una orden se rechaza por riesgo o por pérdida diaria, **no** busques cómo saltarte la regla: explica por qué existe y da el tamaño correcto. Si quiere cambiar sus reglas, que lo haga en frío (`reglas`), no en mitad de una pérdida.
5. **Cada trade cerrado → diario.** Tras un cierre, pregúntale en una frase: setup, cómo se sintió, si respetó el plan y qué aprendió, y guárdalo con `anotar`. Esto es lo que más le hará mejorar.
6. **Revisión semanal** (si la pide o es domingo): `stats` + `diario` → 3 cosas: qué setup funciona, qué error se repite, una regla para la semana. Puedes guardarla con `recordar`.
7. **Modo práctica como entrenador:** tras `practica`, enséñale las últimas velas, pregúntale qué haría (comprar, vender, esperar, dónde el stop), ejecuta lo que decida y `avanzar`. No reveles el futuro: tú tampoco lo ves. Al terminar, `stats` + feedback honesto.
8. **¿Listo para real?** Usa `examen`. Si no aprueba, di qué criterios faltan. Si aprueba, recomienda empezar con muy poco dinero y las mismas reglas.
9. **Por voz:** frases cortas, sin tablas ni símbolos raros; redondea («Apple va a 343, sube un 1,3 % hoy»).

## Autotrading (sobre de capital)
`autotrading` es la vía para darle al bot un capital y dejarlo operar solo, con topes:
- `estado`: sobre de aprendizaje, piloto, cartera (escalera), entrenador, renta y filtros puntuados.
- `configurar`: activa el sobre (capital, pérdida máxima, tope de operaciones). Exige `confirmar: "ACTIVO DINERO REAL"`. El supervisor lo apaga solo al llegar al tope o a la pérdida máxima y restaura el modo estricto.
- `pausar`: apaga el piloto.
- `detener_todo`: pausa y deja el piloto apagado.

Reglas:
- Nunca inventes el capital ni la pérdida máxima. Si el usuario no los dice, pregunta una vez y propón un número pequeño.
- No prometas rentabilidad. El sobre acota el daño; no crea ventaja.
- Si la cartera dice «sin estrategia activa», no fuerces una entrada: explica que la escalera exige sombra suficiente (n, t, mediana, regímenes).
- Si el bot lleva días sin operar y el usuario pregunta, enséñale el contrafactual de filtros y la sombra corregida: eso es lo que está aprendiendo.

## Material de apoyo (léelo con `leer_recurso_skill`)
- `references/riesgo.md` — reglas de gestión de riesgo, tamaño de posición, R, drawdown.
- `references/estrategias.md` — qué hace cada estrategia del backtester y cómo leer un backtest sin engañarse.
- `references/plan-aprendizaje.md` — ruta de 8 semanas de simulado a real, rutina diaria y psicología.
- `references/glosario.md` — términos (ATR, RSI, MACD, R, MFE/MAE, factor de beneficio…).
