(() => {
  'use strict';

  const panel = document.createElement('section');

  panel.style.cssText =
    'position:fixed;bottom:20px;right:20px;z-index:9999;' +
    'width:280px;padding:16px;background:#0f172a;' +
    'border:1px solid #334155;border-radius:12px;color:white';

  panel.innerHTML = `
    <strong>Endpoint Identity — DEV</strong>
    <p id="pk-status">Not verified</p>
    <button id="pk-register">Register Passkey</button>
    <button id="pk-login">Verify Passkey</button>
    <button id="pk-logout">Logout</button>
    <p>Identity only — Live dispatch disabled</p>
  `;

  document.body.appendChild(panel);

  const status = panel.querySelector('#pk-status');

  async function call(action, response, enrollment) {
    const headers = {
      'Content-Type': 'application/json'
    };

    if (enrollment) {
      headers['X-Nexus-Enrollment'] = enrollment;
    }

    const result = await fetch(
      '/api/nexus/v1/passkey-dev',
      {
        method: 'POST',
        credentials: 'same-origin',
        cache: 'no-store',
        redirect: 'error',
        headers,
        body: JSON.stringify({ action, response })
      }
    );

    const data = await result.json();

    if (
      !result.ok ||
      data.mode !== 'passkey_dev_identity_only' ||
      data.endpoint_authorized !== false ||
      data.dispatch_executed !== false ||
      data.automated_response_allowed !== false
    ) {
      throw new Error('PASSKEY_REQUEST_DENIED');
    }

    return data;
  }

  let busy = false;

  async function run(task) {
    if (busy) return;
    busy = true;

    try {
      await task();
    } catch {
      status.textContent = 'Verification denied';
    } finally {
      busy = false;
    }
  }

  panel.querySelector('#pk-register').onclick = () =>
    run(async () => {
      const enrollment = window.prompt(
        'DEV enrollment token'
      );

      if (!enrollment) return;

      const data = await call(
        'register-options', undefined, enrollment
      );

      const response =
        await SimpleWebAuthnBrowser.startRegistration({
          optionsJSON: data.options
        });

      await call(
        'register-verify', response, enrollment
      );

      status.textContent = 'Registered — Verify Passkey';
    });

  panel.querySelector('#pk-login').onclick = () =>
    run(async () => {
      const data = await call('login-options');

      const response =
        await SimpleWebAuthnBrowser.startAuthentication({
          optionsJSON: data.options
        });

      const verified = await call(
        'login-verify', response
      );

      if (
        verified.ok !== true ||
        verified.identity_verified !== true
      ) {
        throw new Error('IDENTITY_NOT_VERIFIED');
      }

      if (
        typeof verified.credential_fingerprint !== 'string' ||
        !/^[a-f0-9]{64}$/.test(verified.credential_fingerprint)
      ) {
        throw new Error('INVALID_CREDENTIAL_FINGERPRINT');
      }

      status.style.overflowWrap = 'anywhere';

      status.textContent =
        'Identity verified — No endpoint permission';

      const fingerprint = document.createElement('p');
      fingerprint.textContent =
        'Credential Fingerprint: ' +
        verified.credential_fingerprint;

      status.appendChild(fingerprint);
    });

  panel.querySelector('#pk-logout').onclick = () =>
    run(async () => {
      await call('logout');
      status.textContent = 'Logged out';
    });


  const btn = document.createElement('button');
  btn.textContent = 'Verify Authorization';
  panel.appendChild(btn);

  btn.onclick = () => run(async () => {
    const result = await call('grant-preview');
    status.textContent = result.dev_grant_verified === true
      ? 'DEV GRANT VERIFIED — PASS'
      : 'Authorization denied';
  });


  const test = document.createElement('button');
  test.textContent = 'Test Request Binding';
  panel.appendChild(test);

  test.onclick = () => run(async () => {
    async function request(body) {
      const r = await fetch('/api/nexus/v1/passkey-dev', {
        method: 'POST',
        credentials: 'same-origin',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(body)
      });
      const d = await r.json();
      if (d.dispatch_executed !== false ||
          d.endpoint_authorized !== false ||
          d.automated_response_allowed !== false) {
        throw Error('SAFETY_CHECK_FAILED');
      }
      return d;
    }

    for (const operation of ['block', 'unblock']) {
      const p = await request({
        action: 'mock-prepare',
        operation,
        ip: '198.51.100.20'
      });
      if (!p.ok) throw Error(p.reason);

      const wrong = await request({
        action: 'mock-confirm',
        request_id: '0'.repeat(32)
      });
      if (wrong.ok ||
          wrong.reason !== 'REQUEST_BINDING_DENIED')
        throw Error('WRONG_ID_TEST_FAILED');

      const body = {
        action: 'mock-confirm',
        request_id: p.request_id
      };

      const result = await request(body);
      if (!result.ok || result.simulated !== true ||
          result.firewall_changed !== false)
        throw Error('CONFIRM_FAILED');

      const replay = await request(body);
      if (replay.ok ||
          replay.reason !== 'AUTHORIZATION_REQUIRED')
        throw Error('REPLAY_TEST_FAILED');
    }

    status.textContent = 'REQUEST BINDING & REPLAY: 6/6 PASS';
  });

  test.textContent = 'Full Integration Test';

  test.onclick = () => run(async () => {
    async function post(url, body) {
      const r = await fetch(url, {
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify(body)
      });
      const d = await r.json();
      if (!r.ok || !d.ok)
        throw Error(d.reason || 'REQUEST_DENIED');
      return d;
    }

    for (const operation of ['block','unblock']) {
      const p = await post('/api/nexus/v1/passkey-dev', {
        action:'mock-prepare',
        operation,
        ip:'198.51.100.20'
      });

      const challenge = await post(
        'http://localhost:39290/prepare', {
          request_id:p.request_id,
          operation,
          ip:p.ip
        });

      const proof = await SimpleWebAuthnBrowser.startAuthentication({
        optionsJSON:challenge.options
      });

      const verified = await post(
        'http://localhost:39290/verify', {
          request_id:p.request_id,
          proof
        });

      const result = await post('/api/nexus/v1/passkey-dev', {
        action:'mock-confirm',
        request_id:p.request_id,
        endpoint_receipt:verified.receipt,
        endpoint_signature:verified.signature
      });

      if (
        result.endpoint_proof_verified !== true ||
        result.transport_payload_verified !== true ||
        result.dispatch_executed !== false ||
        result.simulated !== true
      ) throw Error('INTEGRATION_FAILED');
    }

    status.textContent =
      'FULL AUTHORIZATION INTEGRATION: PASS — NO LIVE DISPATCH';
  });

  function updateVisibility() {
    panel.hidden = location.hash !== '#alerts';
  }

  window.addEventListener(
    'hashchange', updateVisibility
  );

  updateVisibility();
})();
