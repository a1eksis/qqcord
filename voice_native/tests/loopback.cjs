// Local Voice Gateway and RTP relay. Only the two QQ peers have DAVE media keys.
'use strict';
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const { spawn } = require('node:child_process');
const udp = require('node:dgram').createSocket('udp4');
const server = require('node:https').createServer({
  key: fs.readFileSync('server.key'),
  cert: fs.readFileSync('server.pem'),
  minVersion: 'TLSv1.3',
});
const host = '127.0.0.1';
const mode = 'aead_aes256_gcm_rtpsize';
const peers = [100, 200].map(id => ({ id, seq: 0, key: crypto.randomBytes(32), sent: 0 }));
const find = id => peers.find(p => p.id === id);
const other = p => peers.find(q => q !== p);
const [a, b] = peers;
const sender = spawn('./sender', [], { stdio: ['pipe', 'pipe', 'inherit'] });
let credentials, transition = 0, stopping = false, exited = 0;
const timer = setTimeout(() => { throw Error('voice loopback timed out'); }, 20000);
process.on('exit', () => {
  for (const child of [sender, a.child, b.child]) if (child?.exitCode === null) child.kill();
});

function send(peer, opcode, data) {
  const size = data.length;
  assert(size < 65536);
  const header = size < 126 ? [128 | opcode, size] : [128 | opcode, 126, size >> 8, size & 255];
  peer.socket.write(Buffer.concat([Buffer.from(header), data]));
}
function text(peer, op, d, numbered = false) {
  const seq = numbered ? ++peer.seq : undefined;
  send(peer, 1, Buffer.from(JSON.stringify({ op, d, seq })));
}
function binary(peer, op, body, tid) {
  const prefix = Buffer.alloc(tid === undefined ? 3 : 5);
  prefix.writeUInt16BE(++peer.seq);
  prefix[2] = op;
  if (tid !== undefined) prefix.writeUInt16BE(tid, 3);
  send(peer, 2, Buffer.concat([prefix, body]));
}
function resumeOnceIdle() {
  if (stopping || !peers.every(p => p.heartbeat && p.quiet && p.sent === 6)) return;
  stopping = true;
  setTimeout(() => peers.forEach(p => send(p, 8, Buffer.from([15, 175]))), 100); // 4015
}

// Discord's external sender generates a proposal and splits the resulting commit and welcome.
require('node:readline').createInterface({ input: sender.stdout }).on('line', line => {
  const [first, second] = line.split(' ').map(value => Buffer.from(value, 'base64'));
  switch (transition++) {
    case 0:
      credentials = first;
      udp.bind(0, host, () => server.listen(0, host, () => peers.forEach(start)));
      break;
    case 1: binary(a, 27, first); break;
    case 2: binary(a, 29, first, 7); binary(b, 30, second, 7); break;
    default: throw Error('unexpected MLS sender output');
  }
});
sender.on('exit', code => assert.equal(code, 0));

function handle(socket, kind, body) {
  if (kind === 8) return socket.end();
  const p = socket.peer;
  if (kind === 2) {
    if (body[0] === 26) {
      assert(!p.package);
      p.package = body.subarray(1);
      if (a.package && b.package) sender.stdin.write(b.package.toString('base64') + '\n');
    } else {
      assert.equal(body[0], 28);
      assert.equal(p, a);
      sender.stdin.end(body.subarray(1).toString('base64') + '\n');
    }
    return;
  }
  assert.equal(kind, 1);
  const { op, d } = JSON.parse(body);
  if (op === 0 || op === 7) {
    assert.equal(d.server_id, '1');
    assert.equal(d.token, 'test');
    const peer = find(Number(d.session_id.split('-')[1]));
    socket.peer = peer;
    peer.socket = socket;
    text(peer, 8, { v: 8, heartbeat_interval: 500 });
    if (op === 7) {
      assert(stopping && !peer.resumed);
      assert.equal(d.seq_ack, peer.seq);
      peer.resumed = true;
      text(peer, 9, null);
    } else {
      assert.equal(d.user_id, String(peer.id));
      assert.equal(d.max_dave_protocol_version, 1);
      text(peer, 2, { ssrc: peer.id, ip: host, port: udp.address().port,
        modes: ['aead_xchacha20_poly1305_rtpsize', mode] });
    }
    return;
  }
  switch (op) {
    case 1:
      assert(!p.selected);
      p.selected = true;
      assert.deepEqual(d, { protocol: 'udp', data: { address: host, port: p.port, mode } });
      text(p, 11, { user_ids: ['100', '200'] }, true);
      binary(p, 25, credentials);
      text(p, 4, { mode, dave_protocol_version: 1, secret_key: [...p.key] });
      break;
    case 3:
      assert(d.seq_ack <= p.seq);
      text(p, 6, { t: d.t });
      p.heartbeat = true;
      resumeOnceIdle();
      break;
    case 5:
      assert.equal(d.ssrc, p.id);
      if (!d.speaking) p.quiet = true;
      resumeOnceIdle();
      break;
    case 15: assert.deepEqual(d, { 42: 0, any: 100 }); break;
    case 23:
      assert.equal(d.transition_id, 7);
      p.active = true;
      if (a.active && b.active) for (const q of peers) {
        const id = other(q).id;
        text(q, 5, { ssrc: id, user_id: String(id), speaking: 1 }, true);
        text(q, 22, { transition_id: 7 }, true);
      }
      break;
    default: throw Error('unexpected opcode ' + op);
  }
}

// Authenticate RTP and relay the first burst under the recipient's transport key.
udp.on('message', (data, address) => {
  if (data.length === 8) return;
  if (data.readUInt16BE() === 1) {
    assert.equal(data.length, 74);
    assert.equal(data.readUInt16BE(2), 70);
    find(data.readUInt32BE(4)).port = address.port;
    data.writeUInt16BE(2);
    data.write(host, 8);
    data.writeUInt16BE(address.port, 72);
    return udp.send(data, address.port, host);
  }
  const p = find(data.readUInt32BE(8));
  const recipient = other(p);
  assert.equal(p.port, address.port);
  assert.equal(data.readUInt16BE(), 0x8078);
  assert.equal(data.readUInt16BE(2), p.sent);
  assert.equal(data.readUInt32BE(4), p.sent * 960);
  assert.equal(data.readUInt32BE(data.length - 4), p.sent);
  const header = data.subarray(0, 12);
  const nonce = Buffer.alloc(12);
  nonce.writeUInt32BE(p.sent++);
  const dec = crypto.createDecipheriv('aes-256-gcm', p.key, nonce);
  dec.setAAD(header);
  dec.setAuthTag(data.subarray(-20, -4));
  const frame = Buffer.concat([dec.update(data.subarray(12, -20)), dec.final()]);
  assert(frame.length > 3 && frame.readUInt16BE(frame.length - 2) === 0xfafa);
  if (p.sent <= 6) {
    nonce.writeUInt32BE(1_000_000 + p.sent);
    const enc = crypto.createCipheriv('aes-256-gcm', recipient.key, nonce);
    enc.setAAD(header);
    const packet = [header, enc.update(frame), enc.final(), enc.getAuthTag(), nonce.subarray(0, 4)];
    udp.send(Buffer.concat(packet), recipient.port, host);
  }
  resumeOnceIdle();
});

server.on('upgrade', (request, socket, head) => {
  assert.equal(request.url, '/?v=8');
  const key = request.headers['sec-websocket-key'];
  const accept = crypto.createHash('sha1').update(key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
  socket.write('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n' +
    'Sec-WebSocket-Accept: ' + accept + '\r\n\r\n');
  socket.on('error', error => {
    if (!stopping || error.code !== 'ECONNRESET') throw error;
  });
  let wire = head;
  socket.on('data', data => {
    wire = Buffer.concat([wire, data]);
    while (wire.length >= 6) {
      const kind = wire[0] & 15;
      let size = wire[1] & 127;
      const pos = size === 126 ? 4 : 2;
      assert((wire[0] & 128) && (wire[1] & 128) && size !== 127);
      if (size === 126) size = wire.readUInt16BE(2);
      const end = pos + 4 + size;
      if (wire.length < end) break;
      const data = wire.subarray(pos + 4, end);
      for (let i = 0; i < size; i++) data[i] ^= wire[pos + i % 4];
      handle(socket, kind, data);
      wire = wire.subarray(end);
    }
  });
});

function start(peer) {
  const args = [String(peer.id), String(server.address().port)];
  peer.child = spawn('./peer', args, { stdio: 'inherit' });
  peer.child.on('exit', code => {
    assert.equal(code, 0);
    if (++exited !== 2) return;
    setTimeout(() => {
      for (const p of peers) assert(p.resumed && p.sent === 12);
      console.log('PASS Voice Gateway v8, UDP, DAVE, heartbeat, resume and 24 Opus packets');
      clearTimeout(timer);
      udp.close();
      server.close();
    }, 100);
  });
}
