#!/usr/bin/env node
/* SPDX-License-Identifier: MIT
 * Host-only regression for reply correlation in the astro WebUI (#407).
 *
 * Replays the frame sequence captured on rig d13e86 at 2026-12-03 21:32Z, where an AF
 * request was answered and the answer was then overwritten, producing "no response" in the
 * browser for a failure that really happened.
 *
 * app.js is a browser file with no module system, so findReply is lifted out of it by
 * source extraction rather than duplicated. If the function is renamed or removed this test
 * fails loudly instead of silently testing nothing.
 */
'use strict';
const fs = require('fs');
const path = require('path');

const SRC = path.join(__dirname, '..', 'container', 'astro', 'webui', 'app.js');
const src = fs.readFileSync(SRC, 'utf8');

/* Extract a top-level function by brace counting. */
function extract(name) {
    const at = src.indexOf('function ' + name + '(');
    if (at < 0) throw new Error('function ' + name + ' not found in app.js');
    let depth = 0, i = src.indexOf('{', at), start = at;
    for (; i < src.length; i++) {
        const c = src[i];
        if (c === '{') depth++;
        else if (c === '}') { depth--; if (depth === 0) return src.slice(start, i + 1); }
    }
    throw new Error('unbalanced braces extracting ' + name);
}

/* findReply closes over S, so give it one. */
function makeLink(recent) {
    const S = { recent: recent };
    const f = new Function('S', extract('findReply') + '; return findReply;');
    return { S: S, findReply: f(S) };
}

let fails = 0;
function check(label, cond, detail) {
    if (cond) { console.log('ok:   ' + label); }
    else { console.log('FAIL: ' + label + (detail ? ' -- ' + detail : '')); fails++; }
}

/* --- the recorded failure -------------------------------------------------------
 * 21:32:03.333  SP_sendMsg code[262] mod:0;f:0;ret:-8   <- the AF answer we need
 * 21:32:03.334  recv_ipc_msg code[262] mod:1;f:0;       <- MF request, 1 ms later
 * 21:32:03.338  updateCameraManualFocus end focus:2 ret:0
 * Newest first, as /api/link emits it. */
const AF_SEQ = 4491, MF_SEQ = 4493;
const frames = [
    { cmd: 262, args: 'mod:1;f:0;ret:0;',   age_ms: 2,  seq: MF_SEQ },
    { cmd: 262, args: 'mod:0;f:0;ret:-8;',  age_ms: 7,  seq: AF_SEQ },
    { cmd: 517, args: 'az:100;el:40;',      age_ms: 9,  seq: 4490 }
];

/* The UI sent AF and the server reported rx_seq 4490 (nothing for 262 had arrived yet). */
const { findReply } = makeLink(frames);
const want = a => /(?:^|;)mod:(\d+)/.test(a) && parseInt(/mod:(\d+)/.exec(a)[1], 10) === 0;

const af = findReply(262, 4490, want);
check('AF reply is found even though a newer 262 frame overwrote the slot',
      !!af && af.args === 'mod:0;f:0;ret:-8;', JSON.stringify(af));
check('the found frame carries the failure code', af && /ret:-8/.test(af.args));

/* The MF frame must NOT satisfy an AF request -- this is what made the UI say "no reply". */
const wrong = findReply(262, MF_SEQ, want);
check('a later MF frame does not satisfy an AF request', wrong === null, JSON.stringify(wrong));

/* --- negative controls ---------------------------------------------------------- */
const empty = makeLink([]);
check('no recent array yields null (server too old to provide it)',
      empty.findReply(262, 0, want) === null);

const before = makeLink([{ cmd: 262, args: 'mod:0;f:0;ret:-8;', age_ms: 1, seq: 10 }]);
check('a frame older than the request is not treated as its reply',
      before.findReply(262, 10, want) === null);

const other = makeLink([{ cmd: 286, args: 'state:1;', age_ms: 1, seq: 20 }]);
check('a frame for a different opcode is not treated as the reply',
      other.findReply(262, 10, want) === null);

/* A reply with no ret: yet must still be found; the caller decides what to do with it. */
const pending = makeLink([{ cmd: 262, args: 'mod:0;f:0;', age_ms: 1, seq: 30 }]);
check('an echo without ret: is returned so the caller can keep waiting',
      pending.findReply(262, 10, want) !== null);

/* Frames lacking seq (older server shape) must never be matched by sequence. */
const noseq = makeLink([{ cmd: 262, args: 'mod:0;f:0;ret:-8;', age_ms: 1 }]);
check('a frame without seq is never matched by sequence',
      noseq.findReply(262, 10, want) === null);

if (fails) { console.log('FAILED: ' + fails + ' correlation check(s)'); process.exit(1); }
console.log('webui reply-correlation tests passed');
