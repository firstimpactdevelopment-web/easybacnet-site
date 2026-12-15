// Easy BACnet remote codes (format v1). Must match RemoteCode in the phone app
// (app/.../share/RemoteCode.kt) byte for byte.
//
//   code    12 characters from ALPHABET (no 0/O, 1/I look-alikes), shown XXXX-XXXX-XXXX
//   PBKDF2-HMAC-SHA256(code, "easybacnet-remote-v1", 200000 rounds) -> 64 bytes
//   bytes  0..31  AES-256-GCM key
//   bytes 32..47  remote id (hex) the server files the remote under
//   blob    base64( 12-byte nonce || AES-GCM(gzip(JSON)) ), additional data = remote id
//
// Share Scan codes are 8 characters; remote codes are 12, so the two never mix.

import { ALPHABET, sealBlob, openBlob } from "./share-crypto.js";

export { ALPHABET };
export const SALT = "easybacnet-remote-v1";
export const ROUNDS = 200000;
export const LENGTH = 12;

const enc = new TextEncoder();
const hex = (u8) => [...u8].map((b) => b.toString(16).padStart(2, "0")).join("");

/** "k7qm 4xpr wd2h" / "K7QM-4XPR-WD2H" -> "K7QM4XPRWD2H", or null. */
export function normalizeRemoteCode(text) {
  const s = String(text || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
  if (s.length !== LENGTH) return null;
  for (const ch of s) if (!ALPHABET.includes(ch)) return null;
  return s;
}

export function formatRemoteCode(code) {
  return code.slice(0, 4) + "-" + code.slice(4, 8) + "-" + code.slice(8);
}

export function newRemoteCode() {
  const r = crypto.getRandomValues(new Uint8Array(LENGTH));
  return [...r].map((b) => ALPHABET[b & 31]).join("");
}

export function newEditKey() {
  return hex(crypto.getRandomValues(new Uint8Array(32)));
}

export async function sha256Hex(text) {
  return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(text))));
}

export async function deriveRemoteKeys(code) {
  const base = await crypto.subtle.importKey("raw", enc.encode(code), "PBKDF2", false, ["deriveBits"]);
  const bits = new Uint8Array(await crypto.subtle.deriveBits(
    { name: "PBKDF2", hash: "SHA-256", salt: enc.encode(SALT), iterations: ROUNDS }, base, 512));
  const key = await crypto.subtle.importKey("raw", bits.slice(0, 32), "AES-GCM", false, ["encrypt", "decrypt"]);
  return { key, id: hex(bits.slice(32, 48)) };
}

export const sealRemote = (obj, keys) => sealBlob(obj, keys, true);
export const openRemote = (b64, keys) => openBlob(b64, keys, true);
