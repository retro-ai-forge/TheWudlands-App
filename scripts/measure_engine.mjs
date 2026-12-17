#!/usr/bin/env node
// Measures a story engine on Cloud Run under load (ARCHITECTURE.md "Capacity"):
// players click through a small looping story at the same time, at rising
// levels, and the script reports the time per click as the caller sees it and
// as the engine logs it (its `ms` field), what Cloud Run turned away, and how
// many players one instance carries.
//
// It calls the engine with your own login, as the project's owner (like the
// checks in scripts/deploy_engines.sh), and changes nothing anywhere: the
// story it plays exists only in the engine's page cache. It costs cents: a
// click is about one vCPU-second, and the default run makes about 500.
//
//   node scripts/measure_engine.mjs                        # engine-test, levels 1,2,4,8, 30 clicks per player
//   node scripts/measure_engine.mjs --levels 1,4 --clicks 20
//   node scripts/measure_engine.mjs --service engine-live  # starts more instances: costs a little more
//   node scripts/measure_engine.mjs --no-logs              # skip reading the engine's log
//   node scripts/measure_engine.mjs --pause 8 --levels 1,4 --clicks 10   # players read 8 s (+-25%) between clicks
//   node scripts/measure_engine.mjs --url http://localhost:8080 --no-auth   # a local engine (npm start in engine/)
//
// Flat-out clicking is a stress test: a real player reads for several seconds
// between clicks. The last lines turn the measured clicks per second into
// players at the same moment, for a click every --think seconds (default 10).
// With --pause, players read between clicks as real ones do, so the engine's
// next fresh worker has time to start: that measures the time a click takes
// for a reading player, not the capacity.

import {execFileSync} from 'node:child_process';
import {randomBytes} from 'node:crypto';
import {performance} from 'node:perf_hooks';

const ENGINE_VERSION_FALLBACK = '1';

function args(argv) {
	const out = {
		service: 'engine-test',
		levels: [1, 2, 4, 8],
		clicks: 30,
		think: 10,
		pause: 0,
		project: process.env.PROJECT || 'thewudlands',
		region: process.env.REGION || 'europe-west1',
		logs: true,
		auth: true,
		url: null
	};
	for (let i = 2; i < argv.length; i++) {
		const a = argv[i];
		const next = () => {
			if (i + 1 >= argv.length) throw new Error(`${a} needs a value`);
			return argv[++i];
		};
		if (a === '--service') out.service = next();
		else if (a === '--levels') out.levels = next().split(',').map(Number);
		else if (a === '--clicks') out.clicks = Number(next());
		else if (a === '--think') out.think = Number(next());
		else if (a === '--pause') out.pause = Number(next());
		else if (a === '--project') out.project = next();
		else if (a === '--region') out.region = next();
		else if (a === '--url') out.url = next().replace(/\/+$/, '');
		else if (a === '--no-logs') out.logs = false;
		else if (a === '--no-auth') out.auth = false;
		else if (a === '--help' || a === '-h') {
			console.log('See the opening comment of scripts/measure_engine.mjs.');
			process.exit(0);
		} else throw new Error(`unknown option ${a}`);
	}
	if (!['engine-test', 'engine-live'].includes(out.service)) {
		throw new Error('--service is engine-test or engine-live');
	}
	if (!out.levels.length || !out.levels.every(n => Number.isInteger(n) && n >= 1 && n <= 50)) {
		throw new Error('--levels are whole numbers from 1 to 50, such as 1,2,4,8');
	}
	if (!Number.isInteger(out.clicks) || out.clicks < 1 || out.clicks > 500) {
		throw new Error('--clicks is a whole number from 1 to 500');
	}
	if (!(out.think > 0)) throw new Error('--think is a number of seconds above 0');
	if (!(out.pause >= 0 && out.pause <= 120)) throw new Error('--pause is a number of seconds from 0 to 120');
	return out;
}

function gcloud(opts, ...rest) {
	try {
		return execFileSync('gcloud', ['--project', opts.project, '--quiet', ...rest], {
			encoding: 'utf8',
			timeout: 60_000,
			stdio: ['ignore', 'pipe', 'pipe']
		}).trim();
	} catch (error) {
		const why = (error.stderr || error.message || '').toString().trim().split('\n').slice(-3).join(' ');
		throw new Error(`gcloud ${rest.slice(0, 3).join(' ')} failed: ${why}\n(run gcloud auth login, then try again)`);
	}
}

// A small story like a real one: two scenes a few paragraphs long, with
// variables, a condition and two ways on each, played in a loop.
const PARAGRAPH =
	'The wind comes down from the ridge and the fire leans away from it. Somewhere below, water runs over stones, ' +
	'and an owl calls twice and falls silent. The packs lie where you dropped them, the straps still dark with rain. ';
const STORY = {
	name: 'Engine measurement',
	storyData: {startPassage: 'p1', ifid: '44444444-4444-4444-8444-444444444444', stylesheet: ''},
	passages: [
		{id: 'p0', name: 'StoryInit', text: '<<set $torches to 3>><<set $steps to 0>>', tags: []},
		{
			id: 'p1',
			name: 'Camp',
			text:
				'<<set $steps += 1>>' + PARAGRAPH.repeat(3) +
				'\n\n<<if $torches gt 0>>You have $torches torches left.<<else>>The torches are gone.<</if>>' +
				'\n\n[[Walk the trail->Trail]]\n[[Rest a while->Camp]]',
			tags: ['camp']
		},
		{
			id: 'p2',
			name: 'Trail',
			text:
				'<<set $steps += 1>><<if $steps % 4 is 0>><<set $torches to Math.max(0, $torches - 1)>><</if>>' +
				PARAGRAPH.repeat(3) + '\n\nStep $steps.\n\n[[Back to camp->Camp]]\n[[Go on->Trail]]',
			tags: []
		}
	]
};
const PARTY = [
	{id: 'm1', name: 'Alrik', might: 7, mercy: 10, courage: 0},
	{id: 'm2', name: 'Brena', might: 5, mercy: 0, courage: 4}
];

class Engine {
	constructor(url, token, snapshotId) {
		this.url = url;
		this.token = token;
		this.snapshotId = snapshotId;
		this.builds = 0;
	}

	async call(call, body) {
		let answer = await this.post(call, {...body, snapshot: {id: this.snapshotId}});
		// A fresh instance has no page for the story yet: send it once.
		if (answer.json?.status === 'unknown_snapshot') {
			this.builds += 1;
			answer = await this.post(call, {...body, snapshot: {id: this.snapshotId, story: STORY}});
		}
		return answer;
	}

	async post(call, body) {
		const started = performance.now();
		let code = 0;
		let json = null;
		try {
			const res = await fetch(`${this.url}/${call}`, {
				method: 'POST',
				headers: {
					'content-type': 'application/json',
					...(this.token ? {authorization: `Bearer ${this.token}`} : {})
				},
				body: JSON.stringify(body),
				signal: AbortSignal.timeout(35_000)
			});
			code = res.status;
			json = await res.json().catch(() => null);
		} catch (error) {
			json = {status: error.name === 'TimeoutError' ? 'client_timeout' : 'network_error'};
		}
		return {code, json, ms: performance.now() - started};
	}
}

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

/** A call, tried again up to twice when Cloud Run turned it away (429) or it
 *  wasn't answered; every try is recorded. */
async function patient(engine, call, body, record) {
	let answer;
	for (let tries = 0; tries < 3; tries++) {
		answer = await engine.call(call, body);
		record(call, answer);
		if (!(answer.code === 429 || answer.code >= 500 || answer.code === 0)) break;
		await sleep(1000);
	}
	return answer;
}

/** One player: start, then click the first way on, `clicks` times, reading
 *  `pause` seconds (+-25%) before each click. Every call names the player's
 *  run, as the control layer does, so a per-run engine keeps its worker. */
async function player(engine, clicks, record, pause = 0) {
	const party = {now: PARTY, leadId: 'm1'};
	const run = randomBytes(12).toString('base64url');
	// Reading players don't all begin at the same moment: their starts are
	// spread over one reading pause.
	if (pause > 0) await sleep(Math.random() * pause * 1000);
	let answer = await patient(engine, 'start', {party, run}, record);
	if (answer.json?.status !== 'ok') return;
	let state = answer.json.state;
	let version = answer.json.engineVersion || ENGINE_VERSION_FALLBACK;
	let label = answer.json.choices?.[0]?.label;
	for (let i = 0; i < clicks && label; i++) {
		if (pause > 0) await sleep(pause * 1000 * (0.75 + Math.random() / 2));
		answer = await patient(engine, 'step', {
			frame: {state, engineVersion: version},
			party: {now: PARTY, shown: PARTY, leadId: 'm1'},
			choice: {label},
			run
		}, record);
		if (answer.json?.status !== 'ok') return;
		state = answer.json.state;
		version = answer.json.engineVersion || version;
		label = answer.json.choices?.[0]?.label;
	}
}

function quantile(sorted, q) {
	if (!sorted.length) return NaN;
	return sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))];
}

const sec = ms => (Number.isFinite(ms) ? `${(ms / 1000).toFixed(2)}s` : '-');
const pad = (text, n) => String(text).padEnd(n);

async function main() {
	const opts = args(process.argv);
	const url = opts.url || gcloud(opts, 'run', 'services', 'describe', opts.service,
		'--region', opts.region, '--format=value(status.url)');
	const token = opts.auth ? gcloud(opts, 'auth', 'print-identity-token') : null;
	const runId = `measure:${new Date().toISOString().replace(/[^0-9]/g, '').slice(0, 14)}:${Math.random().toString(36).slice(2, 8)}`;
	const engine = new Engine(url, token, runId);

	console.log(`${opts.url ? 'local engine' : opts.service}  ${url}`);
	console.log(`levels ${opts.levels.join(', ')} players, ${opts.clicks} clicks each, ` +
		(opts.pause > 0 ? `reading about ${opts.pause} s before each click\n` : 'clicking flat out\n'));

	// Wake the instance (min instances 0) and build the story's page; not counted.
	const wake = [];
	await player(engine, 3, (call, answer) => wake.push(answer));
	const first = wake[0];
	if (!first || first.code !== 200 || first.json?.status !== 'ok') {
		throw new Error(`the engine didn't answer the first call: HTTP ${first?.code} ${JSON.stringify(first?.json)?.slice(0, 200)}`);
	}
	console.log(`warm-up: first call ${sec(first.ms)} (a cold start and the story's page built), then ${wake.slice(1).map(a => sec(a.ms)).join(', ')}\n`);

	const results = [];
	for (const level of opts.levels) {
		const calls = [];
		const startedAt = new Date();
		const t0 = performance.now();
		await Promise.all(Array.from({length: level}, () =>
			player(engine, opts.clicks, (call, answer) => calls.push({call, ...answer}), opts.pause)));
		const wall = performance.now() - t0;
		const steps = calls.filter(c => c.call === 'step');
		const startedOk = calls.filter(c => c.call === 'start' && c.code === 200 && c.json?.status === 'ok').length;
		const ok = steps.filter(c => c.code === 200 && c.json?.status === 'ok').map(c => c.ms).sort((a, b) => a - b);
		const turnedAway = steps.filter(c => c.code === 429).length;
		const other = steps.length - ok.length - turnedAway;
		const otherKinds = {};
		for (const c of steps) {
			if (c.code === 200 && c.json?.status === 'ok' || c.code === 429) continue;
			const kind = c.code === 200 ? c.json?.status : `HTTP ${c.code || 'none'}`;
			otherKinds[kind] = (otherKinds[kind] || 0) + 1;
		}
		results.push({level, startedAt, endedAt: new Date(), wall, ok, turnedAway, other, otherKinds, playing: startedOk});
	}

	console.log(`${pad('players', 8)}${pad('played', 8)}${pad('ok', 6)}${pad('429', 6)}${pad('other', 7)}${pad('clicks/s', 10)}${pad('p50', 8)}${pad('p90', 8)}${pad('p99', 8)}max`);
	for (const r of results) {
		const perSecond = r.ok.length / (r.wall / 1000);
		r.perSecond = perSecond;
		console.log(
			`${pad(r.level, 8)}${pad(r.playing, 8)}${pad(r.ok.length, 6)}${pad(r.turnedAway, 6)}${pad(r.other, 7)}${pad(perSecond.toFixed(2), 10)}` +
			`${pad(sec(quantile(r.ok, 0.5)), 8)}${pad(sec(quantile(r.ok, 0.9)), 8)}${pad(sec(quantile(r.ok, 0.99)), 8)}${sec(r.ok.at(-1))}`
		);
		if (Object.keys(r.otherKinds).length) console.log(`        other: ${JSON.stringify(r.otherKinds)}`);
	}
	if (engine.builds > 1) {
		console.log(`\nThe story's page was built ${engine.builds} times: about once per instance that took calls.`);
	}

	if (opts.logs && !opts.url) {
		console.log('\nReading the engine\'s own times from its log (waiting 30 s for the lines to arrive)...');
		await new Promise(resolve => setTimeout(resolve, 30_000));
		const since = results[0].startedAt.toISOString();
		const filter = [
			'resource.type="cloud_run_revision"',
			`resource.labels.service_name="${opts.service}"`,
			'jsonPayload.call="step"',
			`timestamp>="${since}"`
		].join(' AND ');
		const raw = gcloud(opts, 'logging', 'read', filter, '--format=json', '--limit=10000', '--order=asc');
		const lines = JSON.parse(raw || '[]')
			.filter(e => e.jsonPayload && Number.isFinite(e.jsonPayload.ms))
			.map(e => ({at: new Date(e.timestamp), ms: e.jsonPayload.ms, play: e.jsonPayload.play, worker: e.jsonPayload.worker}));
		console.log(`${pad('players', 8)}${pad('lines', 7)}${pad('engine p50', 12)}${pad('p90', 8)}${pad('max', 8)}${pad('click p50', 11)}kept   ` +
			'(the engine\'s time from taking the call to answering; the click itself; calls a kept worker played)');
		for (const r of results) {
			const inLevel = lines.filter(l => l.at >= r.startedAt && l.at <= r.endedAt);
			const ms = inLevel.map(l => l.ms).sort((a, b) => a - b);
			const play = inLevel.map(l => l.play).filter(Number.isFinite).sort((a, b) => a - b);
			const kept = inLevel.filter(l => l.worker === 'kept').length;
			console.log(`${pad(r.level, 8)}${pad(ms.length, 7)}${pad(sec(quantile(ms, 0.5)), 12)}${pad(sec(quantile(ms, 0.9)), 8)}${pad(sec(ms.at(-1)), 8)}` +
				`${pad(play.length ? sec(quantile(play, 0.5)) : '-', 11)}${play.length ? kept + '/' + inLevel.length : '-'}`);
		}
	}

	if (opts.pause > 0) {
		console.log(`\nWith players reading about ${opts.pause} s between clicks, the clicks per second show the load, not the capacity:` +
			' for the capacity run it without --pause.');
		return;
	}
	const best = Math.max(...results.map(r => r.perSecond));
	const players = Math.floor(best * opts.think);
	console.log(
		`\nThe most clicks per second measured: ${best.toFixed(2)}. At a click every ${opts.think} s per player, ` +
		`that carries about ${players} players at the same moment` +
		(opts.url ? ' on this machine.'
			: opts.service === 'engine-test' ? ' on one instance (engine-test runs one at most).'
			: ' with the instances Cloud Run started for this run.')
	);
}

main().catch(error => {
	console.error(`\nFAILED: ${error.message}`);
	process.exit(1);
});
