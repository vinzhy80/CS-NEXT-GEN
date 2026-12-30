'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');

const token = 'A'.repeat(43);
process.env.CONTENT_STUDIO_BRIDGE_TOKEN = token;
const { isBridgeRequestAuthorized } = require('../android/app/src/main/assets/bridge-auth');
function authorize(req, urlObj, expectedToken = token) {
  return isBridgeRequestAuthorized(req, urlObj, expectedToken);
}

function request(method, path, headers = {}) {
  return {
    method,
    headers,
  };
}

function url(path) {
  return new URL(path, 'http://127.0.0.1:8765');
}

test('Bearer authentication remains valid for normal bridge requests', () => {
  assert.equal(
    authorize(
      request('POST', '/csnext/studio/sessions', { authorization: `Bearer ${token}` }),
      url('/csnext/studio/sessions'),
    ),
    true,
  );
});

test('query authentication is limited to GET media stream and thumbnail routes', () => {
  for (const path of ['/api/media/stream', '/api/media/thumb']) {
    assert.equal(
      authorize(request('GET', path), url(`${path}?access_token=${token}`)),
      true,
    );
  }
  for (const path of ['/api/media/stream', '/api/media/thumb']) {
    assert.equal(
      authorize(request('POST', path), url(`${path}?access_token=${token}`)),
      false,
    );
  }
});

test('Studio asset download and thumbnail accept query auth only for GET', () => {
  const base = '/csnext/studio/sessions/session-id/assets/asset-id';
  for (const suffix of ['download', 'thumb']) {
    const path = `${base}/${suffix}`;
    assert.equal(
      authorize(request('GET', path), url(`${path}?access_token=${token}`)),
      true,
    );
    assert.equal(
      authorize(request('POST', path), url(`${path}?access_token=${token}`)),
      false,
    );
  }
});

test('query authentication is not accepted for arbitrary Studio API routes', () => {
  const path = '/csnext/studio/sessions/session-id/compositions';
  assert.equal(
    authorize(request('GET', path), url(`${path}?access_token=${token}`)),
    false,
  );
});

test('invalid installation tokens are rejected', () => {
  assert.equal(
    authorize(request('GET', '/api/media/stream'), url(`/api/media/stream?access_token=${token}`), 'short'),
    false,
  );
});
