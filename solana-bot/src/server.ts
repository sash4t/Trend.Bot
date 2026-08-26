import 'dotenv/config';
import Fastify from 'fastify';
import cors from '@fastify/cors';
import fastifyStatic from '@fastify/static';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { buildSwap, config, discover, quote, score, snapshot, SOL_MINT } from './core.js';

const app = Fastify({ logger: true });
await app.register(cors, { origin: true });
const here = dirname(fileURLToPath(import.meta.url));
await app.register(fastifyStatic, { root: join(here, '../web'), prefix: '/' });

app.get('/api/health', async () => ({
  ok: true,
  heliusConfigured: Boolean(config.heliusKey),
  executionMode: 'wallet-confirmed',
  maxPositionSol: config.maxPositionSol,
  maxSlippageBps: config.maxSlippageBps,
}));

app.get('/api/discover', async req => {
  const limit = Math.max(1, Math.min(30, Number((req.query as any)?.limit ?? 12)));
  const mints = await discover(limit);
  const rows = await Promise.all(mints.map(async mint => {
    try {
      const s = await snapshot(mint);
      return { ...s, score: score(s) };
    } catch (error) {
      return { mint, error: error instanceof Error ? error.message : String(error) };
    }
  }));
  return rows;
});

app.get('/api/score/:mint', async req => {
  const s = await snapshot((req.params as any).mint);
  return { snapshot: s, score: score(s) };
});

app.post('/api/entry-quote', async req => {
  const body = req.body as any;
  const sol = Math.min(config.maxPositionSol, Math.max(0.001, Number(body.sol ?? config.maxPositionSol)));
  const amount = String(Math.round(sol * 1_000_000_000));
  const s = await snapshot(String(body.mint));
  const scored = score(s);
  if (scored.verdict !== 'BUY') return { ok: false, reason: 'risk/score gate did not authorize an entry', scored };
  const q = await quote(SOL_MINT, s.mint, amount);
  return { ok: true, scored, quote: q, positionSol: sol };
});

app.post('/api/swap/build', async req => {
  const body = req.body as any;
  if (!body?.quoteResponse || !body?.userPublicKey) throw new Error('quoteResponse and userPublicKey are required');
  return buildSwap(body.quoteResponse, String(body.userPublicKey));
});

app.setErrorHandler((error, _req, reply) => {
  reply.status(400).send({ ok: false, error: error.message });
});

const port = Number(process.env.PORT ?? 8787);
await app.listen({ port, host: '0.0.0.0' });
