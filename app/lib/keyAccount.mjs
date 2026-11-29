// The Polkadot account behind a login key (see loginKey.mjs).
//
// The 12 words of the key go into the keyring as sr25519 with no derivation path,
// the same account a wallet makes when it imports them, so moving to a wallet
// later moves no data. The pair only ever signs the login message; it never
// signs a payment. Loads the crypto code (WebAssembly), so the site imports this
// module only when a key is actually used.

import { Keyring } from '@polkadot/keyring';
import { cryptoWaitReady, signatureVerify } from '@polkadot/util-crypto';
import { stringToU8a, u8aToHex, u8aWrapBytes } from '@polkadot/util';
import { keyToWords } from './loginKey.mjs';

/** @typedef {import('@polkadot/keyring/types').KeyringPair} KeyringPair */

/**
 * @param {Uint8Array} bytes the key's 16 bytes
 * @returns {Promise<KeyringPair>} address in Polkadot format (starts with 1)
 */
export async function accountFromKey(bytes) {
  await cryptoWaitReady();
  return new Keyring({ type: 'sr25519', ss58Format: 0 }).addFromMnemonic(keyToWords(bytes));
}

/**
 * Signs the login challenge the way a wallet's signRaw({ type: 'bytes' }) does:
 * over <Bytes>message</Bytes>. backend/auth.py checks it like any wallet signature.
 * @param {KeyringPair} pair
 * @param {string} message
 * @returns {string} 0x-prefixed hex
 */
export function signLogin(pair, message) {
  return u8aToHex(pair.sign(u8aWrapBytes(stringToU8a(message))));
}

/**
 * @param {string} address
 * @param {string} message
 * @param {string} signature
 */
export function verifyLogin(address, message, signature) {
  return signatureVerify(u8aWrapBytes(stringToU8a(message)), signature, address).isValid;
}
