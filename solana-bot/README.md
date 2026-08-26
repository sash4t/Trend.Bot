# Signal Foundry Solana Trader

Standalone GitHub-native Solana memecoin research + wallet-confirmed trading service.

## What it does

- Scans recent Solana token profiles from a public DEX feed.
- Pulls token metadata, supply and top-holder data through Helius when configured.
- Applies hard risk gates for active mint/freeze authority, liquidity and holder concentration.
- Scores order flow, volume and concentration into BUY / HOLD / BLOCK.
- Requests executable Jupiter-compatible quotes.
- Builds live swap transactions server-side.
- Sends the serialized transaction to the browser wallet so the user explicitly approves each live trade.

The service never accepts, stores or transmits a seed phrase or private key.

## Run locally

```bash
cd solana-bot
cp .env.example .env
npm install
npm run dev
```

Open `http://localhost:8787`.

Add a Helius API key to `.env` for authority and top-holder checks:

```bash
HELIUS_API_KEY=your_key_here
```

## Safety defaults

The default configuration caps an entry at 0.05 SOL, limits quote slippage to 100 bps, requires at least $15,000 liquidity, blocks tokens whose top 10 holders exceed 25%, and requires a composite score of 70.

All unknown critical risk data is treated conservatively in the scoring path. Do not use a primary wallet; use a dedicated low-balance trading wallet.

## Architecture

`src/core.ts` contains the data adapters, scoring engine and router adapter. `src/server.ts` exposes the scanner, score, entry-quote and swap-build API. `web/index.html` is the minimal operator console and Phantom signing flow.

## Next engineering steps

1. Replace profile-based discovery with a lower-latency Pump.fun/PumpSwap or Yellowstone/Helius stream.
2. Add dev-wallet provenance, bundle/cluster analysis and holder-graph heuristics.
3. Persist score files and positions in Postgres.
4. Add exit monitoring, take-profit tranches, trailing stops and explicit sell approvals.
5. Add RPC health, stale-data lockouts, idempotency and transaction reconciliation.
6. Add backtesting/replay against historical launches before increasing size.
