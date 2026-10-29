# DMN Trader

Simulador profesional de trading con **datos reales** (Yahoo Finance) y dinero **simulado**. Python 3 sin dependencias.

- **Mesa:** gráfico de velas (medias, Bollinger, VWAP, RSI), lista de vigilancia, órdenes de mercado / límite / stop / stop-límite / trailing, brackets SL+TP (OCO), largos y cortos, divisas convertidas a la moneda de la cuenta.
- **Riesgo:** % máximo por operación (rechaza órdenes que lo superen y da el tamaño correcto), pérdida diaria máxima (bloquea el día), máximo de posiciones, apalancamiento, stop obligatorio.
- **Diario:** cada trade con R, MFE/MAE, setup, emoción, si respetaste el plan y la lección.
- **Estadísticas:** acierto, factor de beneficio, esperanza, R medio, drawdown, Monte Carlo, por setup/símbolo/día y el **examen «¿listo para dinero real?»**.
- **Backtest:** 7 estrategias, comisiones y deslizamiento, stop/objetivo por ATR, tamaño por riesgo, comparación con comprar y mantener, Sharpe/Sortino/Calmar, Monte Carlo y optimizador con validación fuera de muestra.
- **Práctica (replay):** un trozo del pasado al azar, vela a vela, sin ver el futuro (→ avanza, espacio = auto).
- **Escáner y alertas** (con aviso a un webhook de Discord opcional).
- **APOLO:** paquete para [APOLO](https://github.com/DMNENGINE/apolo): se instala desde la tienda, APOLO arranca el motor y añade una pestaña al panel.

## Con APOLO (recomendado)
1. Necesitas **Python 3.10+** (python.org). Si falta `numpy`, la pestaña lo instala con un botón.
2. En APOLO: **Skills → Explorar → DMN Trader → Instalar** (o `POST /v1/plugins/instalar {"fuente":"DMNENGINE/dmn-trader"}`).
3. Aparece **Trading** en el menú del panel. APOLO arranca el motor en un puerto libre, lo reinicia si se cae y lo para al cerrarse.
   El token del motor se guarda cifrado en la bóveda de APOLO.
4. El agente usa `trader_consultar` (lectura), `trader_operar` (simulado) y `trading_autopiloto` (enjambre simulado con duración y pérdida máxima).
5. **Piloto con dinero real (GMGN):** apagado por defecto. Solo desde la pestaña: clave API de GMGN (cifrada), límites, escribir
   «ACTIVO DINERO REAL» y aprobarlo en APOLO. El pánico de APOLO (Ctrl+Alt+Esc) lo pausa. Requiere `gmgn-cli` instalado y configurado.
   Antes de comprar se exige que el coste fijo (gas + renta de la cuenta del token) no pase del 5 % del importe, que la ruta de
   ida y vuelta no pase del 8 % y que la fuente tenga una estrategia que haya ganado en vivo (o permiso explícito). El ticket
   mínimo viable se calcula con los recibos reales. Ver `AUDITORIA-2026-10-27.md`.
   **Renta:** cada token nuevo retiene ~0,0015–0,002 SOL en su cuenta. El panel muestra cuánto hay recuperable; se cierra con
   `python -m trader.renta <wallet> --cerrar --si` (requiere `DMN_SOLANA_KEY`; GMGN firma los swaps, no las cuentas) o desde
   Phantom/Solflare. Con `cerrar_cuentas` activo, el piloto la reclama solo si hay clave.
6. Otros equipos (p. ej. una Raspberry Pi) se unen como nodos: en la pestaña, «Permitir que otros equipos se unan» → «Datos para unir…».

El paquete está firmado con la clave de DMNENGINE (`FIRMA.json`): APOLO solo carga su pestaña dentro del panel si la firma cuadra.

## Uso sin APOLO
- `iniciar.bat` → servidor en segundo plano + panel en http://127.0.0.1:8777
- En la Pi u otro equipo: `DMN_TRADER_TOKEN=secreto python3 -m trader.servidor --host 0.0.0.0` (el token se pide fuera de localhost).
- Datos en `datos/trader.db` (SQLite). Prueba: `python tests/prueba_motor.py`.

## Arranque automático en el PC
- `arranque-pc.ps1` arranca y vigila el motor en el puerto 8777: si se cae, lo relanza cada 30 s. Se ejecuta al
  iniciar sesión con el acceso directo `DMN Trader.lnk` de la carpeta Inicio de Windows.
- El plugin de APOLO usa el **motor externo** (`http://127.0.0.1:8777`): con el motor arriba, la pestaña Trading
  conecta sola y no arranca un segundo motor (evita dos bases de datos y dos pilotos).
- Log: `datos/arranque.log`. Si mueves el repo de sitio, actualiza la ruta del acceso directo.

Los precios de acciones pueden ir con algo de retraso; las órdenes de acciones solo se ejecutan con el mercado abierto. No es asesoramiento financiero.

## Varios equipos (central y nodos)
Un equipo hace de **central** y los demás se unen como **nodos** con su propio enjambre:
- Central: `DMN_TRADER_TOKEN=<secreto> python3 -m trader.servidor --host 0.0.0.0` (en Linux, como servicio systemd con el token en `.env`).
  Panel: `http://<ip-de-la-central>:8777/#token=<token>` (se recuerda en el navegador).
- Nodo: `DMN_TRADER_CENTRAL=http://<ip-de-la-central>:8777 DMN_TRADER_CENTRAL_TOKEN=<token> DMN_TRADER_NODO=<nombre> python3 -m trader.servidor`.
  En Windows, `servidor-pc.bat` / `enjambre-pc.bat` leen la URL de `datos\central.txt` y el token de `datos\central_token.txt`.

## El reto de APOLO (`trader/agente.py`)
Agente que opera solo con microoperaciones (1m/5m/15m), hace la autopsia de cada pérdida, aplica arreglos, y al quebrar prueba candidatos en datos reales recientes antes del siguiente intento. Pestaña «🤖 APOLO» del panel o `trader.py agente …` desde APOLO.
