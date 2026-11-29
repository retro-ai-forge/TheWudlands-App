// Login keys for players without a wallet.
//
// A key is 16 random bytes, written as WUDLANDS- and 7 groups of 4 characters:
//   - 26 characters hold the bytes in Crockford base32 (digits and capitals
//     without I, L, O, U); 128 bits padded with two zero bits at the end to 130,
//   - 2 check characters make the 28 a Reed-Solomon code over GF(32), so every
//     typo of one or two characters, and every two neighbours swapped, is caught,
//     and a single typo can be pointed at ("probably in group 3").
// The same 16 bytes are the entropy of a 12-word BIP39 phrase; keyAccount.mjs
// turns the phrase into the player's Polkadot account. So the key IS the
// account's secret: it never goes into a web address, a QR code, an email or a log.
//
// Plain JavaScript (typed with JSDoc) so the site and scripts/make-key.mjs share
// this one copy. Tests: node --test scripts/make-key.test.mjs

import { entropyToMnemonic, mnemonicToEntropy } from '@scure/bip39';
import { wordlist } from '@scure/bip39/wordlists/english';

export const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';
export const PREFIX = 'WUDLANDS';
export const KEY_BYTES = 16;
const DATA_CHARS = 26; // ceil(128 / 5)
const KEY_CHARS = DATA_CHARS + 2; // 7 groups of 4
const GROUP = 4;
const VALUES = new Map([...ALPHABET].map((ch, i) => [ch, i]));
// Whitespace and every dash a keyboard or a word processor might put in.
const SEPARATORS = /[\s\-‐-―−]/g;

// --- GF(32) with x^5 + x^2 + 1; alpha = 2 -----------------------------------
/** @type {number[]} */ const EXP = new Array(62);
/** @type {number[]} */ const LOG = new Array(32);
for (let i = 0, v = 1; i < 31; i++) {
  EXP[i] = EXP[i + 31] = v;
  LOG[v] = i;
  v <<= 1;
  if (v & 32) v ^= 0b100101;
}
/** @param {number} a @param {number} b */
const mul = (a, b) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);
/** @param {number} a @param {number} b (never 0) */
const div = (a, b) => (a ? EXP[LOG[a] + 31 - LOG[b]] : 0);
// Generator polynomial (x + alpha)(x + alpha^2) = x^2 + G1 x + G0.
const G1 = EXP[1] ^ EXP[2];
const G0 = EXP[3];

/** The 2 check symbols for 26 data symbols (systematic encoding). @param {number[]} data */
function checkSymbols(data) {
  let r0 = 0;
  let r1 = 0;
  for (const s of data) {
    const feedback = s ^ r0;
    r0 = r1 ^ mul(feedback, G1);
    r1 = mul(feedback, G0);
  }
  return [r0, r1];
}

/** The codeword evaluated at alpha^k; 0 for k = 1 and 2 on a valid key. @param {number[]} symbols @param {number} k */
function syndrome(symbols, k) {
  const x = EXP[k];
  let v = 0;
  for (const s of symbols) v = mul(v, x) ^ s;
  return v;
}

/**
 * Where a single typo would be, or -1 if the symbols are valid or hold more than one typo
 * in a way that points nowhere. Only a hint: two typos can point at the wrong place.
 * @param {number[]} symbols
 * @returns {{ valid: boolean, at: number }}
 */
function check(symbols) {
  const s1 = syndrome(symbols, 1);
  const s2 = syndrome(symbols, 2);
  if (s1 === 0 && s2 === 0) return { valid: true, at: -1 };
  if (s1 === 0 || s2 === 0) return { valid: false, at: -1 };
  const degree = LOG[div(s2, s1)];
  const at = symbols.length - 1 - degree;
  return { valid: false, at: at >= 0 ? at : -1 };
}

// --- base32 -------------------------------------------------------------------

/** @param {Uint8Array} bytes @returns {number[]} 5-bit symbols, zero bits padded at the end */
function toSymbols(bytes) {
  const out = [];
  let acc = 0;
  let bits = 0;
  for (const byte of bytes) {
    acc = (acc << 8) | byte;
    bits += 8;
    while (bits >= 5) {
      bits -= 5;
      out.push((acc >> bits) & 31);
    }
    acc &= (1 << bits) - 1;
  }
  if (bits > 0) out.push((acc << (5 - bits)) & 31);
  return out;
}

/** @param {number[]} symbols @returns {{ bytes: Uint8Array, rest: number }} */
function fromSymbols(symbols) {
  const bytes = [];
  let acc = 0;
  let bits = 0;
  for (const s of symbols) {
    acc = (acc << 5) | s;
    bits += 5;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((acc >> bits) & 255);
    }
    acc &= (1 << bits) - 1;
  }
  return { bytes: Uint8Array.from(bytes), rest: acc };
}

// --- keys ---------------------------------------------------------------------

export class KeyError extends Error {
  /**
   * @param {'length' | 'letter-u' | 'character' | 'typo'} code
   * @param {string} message meant for the player
   * @param {number | null} group 1-7 when the problem can be placed
   */
  constructor(code, message, group = null) {
    super(message);
    this.name = 'KeyError';
    this.code = code;
    this.group = group;
  }
}

/** @returns {Uint8Array} 16 bytes from the browser's (or Node's) secure random source */
export function newKeyBytes() {
  return globalThis.crypto.getRandomValues(new Uint8Array(KEY_BYTES));
}

/** @param {Uint8Array} bytes @returns {string} WUDLANDS-XXXX-...-XXXX */
export function formatKey(bytes) {
  if (!(bytes instanceof Uint8Array) || bytes.length !== KEY_BYTES) {
    throw new TypeError(`a key holds exactly ${KEY_BYTES} bytes`);
  }
  const data = toSymbols(bytes);
  const chars = [...data, ...checkSymbols(data)].map((v) => ALPHABET[v]).join('');
  return [PREFIX, ...(chars.match(/.{4}/g) ?? [])].join('-');
}

/** @param {number} i */
const groupOf = (i) => Math.floor(i / GROUP) + 1;

/**
 * Reads a key the way a person may type it back: any case, with or without WUDLANDS
 * and the dashes, O for 0, I or L for 1.
 * @param {string} text
 * @returns {Uint8Array} the 16 bytes
 * @throws {KeyError}
 */
export function parseKey(text) {
  let s = String(text).normalize('NFKC').toUpperCase().replace(SEPARATORS, '');
  // Drop the word before mapping letters: WUDLANDS has an L (and a U).
  if (s.startsWith(PREFIX)) s = s.slice(PREFIX.length);
  s = s.replace(/O/g, '0').replace(/[IL]/g, '1');

  if (s.length !== KEY_CHARS) {
    const hint = s.startsWith('WUD') ? ' Check the word WUDLANDS at the start.' : '';
    throw new KeyError(
      'length',
      `A key is WUDLANDS and 7 groups of 4 characters. This one has ${s.length} characters.${hint}`,
    );
  }
  for (let i = 0; i < s.length; i++) {
    if (VALUES.has(s[i])) continue;
    if (s[i] === 'U') {
      throw new KeyError('letter-u', `Group ${groupOf(i)} has a U, and keys never use U. Is it a V?`, groupOf(i));
    }
    throw new KeyError(
      'character',
      `Group ${groupOf(i)} has "${s[i]}", which keys don't use. Keys have only digits and letters.`,
      groupOf(i),
    );
  }

  const symbols = [...s].map((ch) => /** @type {number} */ (VALUES.get(ch)));
  const { valid, at } = check(symbols);
  if (!valid) {
    throw at >= 0
      ? new KeyError('typo', `There is a typo, probably in group ${groupOf(at)}. Compare it with what you wrote down.`, groupOf(at))
      : new KeyError('typo', 'There is a typo in this key. Compare it with what you wrote down.');
  }
  const { bytes, rest } = fromSymbols(symbols.slice(0, DATA_CHARS));
  if (rest !== 0) {
    // Only reachable with three or more typos: valid check, but bits a key never sets.
    throw new KeyError('typo', 'There is a typo in this key. Compare it with what you wrote down.');
  }
  return bytes;
}

/** @param {Uint8Array} bytes @returns {string} the 12 words a wallet imports */
export function keyToWords(bytes) {
  return entropyToMnemonic(bytes, wordlist);
}

/** @param {string} words @returns {Uint8Array} */
export function wordsToBytes(words) {
  return mnemonicToEntropy(words.trim().toLowerCase().split(/\s+/).join(' '), wordlist);
}
