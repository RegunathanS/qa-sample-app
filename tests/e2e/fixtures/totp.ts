import { createHmac } from 'node:crypto';

/** Minimal base32 (RFC 4648) decode for TOTP secrets. */
function base32Decode(input: string): Buffer {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bits = 0;
  let value = 0;
  const out: number[] = [];
  for (const ch of input.replace(/=+$/, '').toUpperCase()) {
    const idx = alphabet.indexOf(ch);
    if (idx === -1) continue;
    value = (value << 5) | idx;
    bits += 5;
    if (bits >= 8) {
      bits -= 8;
      out.push((value >> bits) & 0xff);
    }
  }
  return Buffer.from(out);
}

/** RFC-6238 TOTP (SHA1 / 30s / 6 digits) - mirrors the SUT's verifier. */
export function totp(secret: string, forMs: number = Date.now()): string {
  const counter = Math.floor(forMs / 1000 / 30);
  const buf = Buffer.alloc(8);
  buf.writeBigUInt64BE(BigInt(counter));
  const digest = createHmac('sha1', base32Decode(secret)).update(buf).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  const code = (digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000;
  return code.toString().padStart(6, '0');
}

export function secondsLeftInWindow(forMs: number = Date.now()): number {
  return 30 - Math.floor((forMs / 1000) % 30);
}
