import { z } from 'zod';

export const SOL_MINT = 'So11111111111111111111111111111111111111112';

export const config = {
  heliusKey: process.env.HELIUS_API_KEY ?? '',
  jupiterBase: process.env.JUPITER_BASE_URL ?? 'https://lite-api.jup.ag/swap/v1',
  maxPositionSol: Number(process.env.MAX_POSITION_SOL ?? 0.05),
  maxSlippageBps: Number(process.env.MAX_SLIPPAGE_BPS ?? 100),
  minLiquidityUsd: Number(process.env.MIN_LIQUIDITY_USD ?? 15000),
  maxTop10Pct: Number(process.env.MAX_TOP10_PCT ?? 25),
  minScore: Number(process.env.MIN_SCORE ?? 70),
};

const Mint = z.string().min(32).max(64);

async function heliusRpc<T>(method: string, params: unknown): Promise<T | null> {
  if (!config.heliusKey) return null;
  const r = await fetch(`https://mainnet.helius-rpc.com/?api-key=${config.heliusKey}`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ jsonrpc: '2.0', id: 'signal-foundry', method, params }),
  });
  if (!r.ok) return null;
  const j = await r.json() as { result?: T };
  return j.result ?? null;
}

export async function discover(limit = 12) {
  const r = await fetch('https://api.dexscreener.com/token-profiles/latest/v1');
  if (!r.ok) throw new Error(`discovery HTTP ${r.status}`);
  const rows = await r.json() as Array<{ chainId?: string; tokenAddress?: string }>;
  return rows.filter(x => x.chainId === 'solana' && x.tokenAddress).slice(0, limit).map(x => x.tokenAddress!);
}

export async function snapshot(rawMint: string) {
  const mint = Mint.parse(rawMint);
  const [dex, supply, largest, asset] = await Promise.all([
    fetch(`https://api.dexscreener.com/latest/dex/tokens/${mint}`).then(async r => r.ok ? r.json() : null),
    heliusRpc<any>('getTokenSupply', [mint]),
    heliusRpc<any>('getTokenLargestAccounts', [mint]),
    heliusRpc<any>('getAsset', { id: mint }),
  ]);
  const pairs = (dex?.pairs ?? []).filter((p: any) => p.chainId === 'solana');
  const pair = pairs.sort((a: any, b: any) => (b.liquidity?.usd ?? 0) - (a.liquidity?.usd ?? 0))[0] ?? null;
  const total = supply?.value?.uiAmount ?? null;
  const top10 = largest?.value && total ? largest.value.slice(0, 10).reduce((n: number, a: any) => n + (a.uiAmount ?? 0), 0) / total * 100 : null;
  const tokenInfo = asset?.token_info ?? null;
  return {
    mint,
    symbol: pair?.baseToken?.symbol ?? asset?.content?.metadata?.symbol ?? null,
    name: pair?.baseToken?.name ?? asset?.content?.metadata?.name ?? null,
    priceUsd: pair?.priceUsd ? Number(pair.priceUsd) : null,
    liquidityUsd: pair?.liquidity?.usd ?? null,
    marketCapUsd: pair?.marketCap ?? pair?.fdv ?? null,
    volume5mUsd: pair?.volume?.m5 ?? null,
    buys5m: pair?.txns?.m5?.buys ?? null,
    sells5m: pair?.txns?.m5?.sells ?? null,
    pairCreatedAt: pair?.pairCreatedAt ?? null,
    top10Pct: top10,
    mintAuthorityActive: tokenInfo ? Boolean(tokenInfo.mint_authority) : null,
    freezeAuthorityActive: tokenInfo ? Boolean(tokenInfo.freeze_authority) : null,
    decimals: supply?.value?.decimals ?? tokenInfo?.decimals ?? null,
    observedAt: new Date().toISOString(),
  };
}

export function score(s: Awaited<ReturnType<typeof snapshot>>) {
  const vetoes: string[] = [];
  if (s.mintAuthorityActive === true) vetoes.push('mint authority active');
  if (s.freezeAuthorityActive === true) vetoes.push('freeze authority active');
  if (s.liquidityUsd == null) vetoes.push('liquidity unknown');
  else if (s.liquidityUsd < config.minLiquidityUsd) vetoes.push('liquidity below threshold');
  if (s.top10Pct == null) vetoes.push('top-10 concentration unknown');
  else if (s.top10Pct > config.maxTop10Pct) vetoes.push('top-10 concentration too high');

  const vol = Math.min(100, ((s.volume5mUsd ?? 0) / Math.max(config.minLiquidityUsd, 1)) * 100);
  const ratio = s.sells5m === 0 ? (s.buys5m ? 3 : 0) : (s.buys5m ?? 0) / Math.max(s.sells5m ?? 0, 1);
  const flow = Math.min(100, Math.max(0, ratio / 2.5 * 100));
  const concentration = s.top10Pct == null ? 0 : Math.max(0, 100 - s.top10Pct * 2);
  const composite = Math.round(vol * 0.3 + flow * 0.3 + concentration * 0.4);
  return { composite: vetoes.length ? 0 : composite, verdict: vetoes.length ? 'BLOCK' : composite >= config.minScore ? 'BUY' : 'HOLD', vetoes };
}

export async function quote(inputMint: string, outputMint: string, amount: string, slippageBps = config.maxSlippageBps) {
  Mint.parse(inputMint); Mint.parse(outputMint);
  const qs = new URLSearchParams({ inputMint, outputMint, amount, slippageBps: String(slippageBps) });
  const r = await fetch(`${config.jupiterBase}/quote?${qs}`);
  if (!r.ok) throw new Error(`quote HTTP ${r.status}`);
  const q = await r.json() as any;
  if (!q.outAmount) throw new Error('no route');
  return q;
}

export async function buildSwap(quoteResponse: unknown, userPublicKey: string) {
  Mint.parse(userPublicKey);
  const r = await fetch(`${config.jupiterBase}/swap`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ quoteResponse, userPublicKey, wrapAndUnwrapSol: true, dynamicComputeUnitLimit: true }),
  });
  if (!r.ok) throw new Error(`swap build HTTP ${r.status}`);
  const j = await r.json() as any;
  if (!j.swapTransaction) throw new Error('router returned no transaction');
  return { swapTransaction: j.swapTransaction, lastValidBlockHeight: j.lastValidBlockHeight ?? null };
}
