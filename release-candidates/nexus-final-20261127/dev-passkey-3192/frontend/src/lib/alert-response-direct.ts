import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { resolveWazuhSource } from "./wazuh-source";
import { canonicalWazuhUid } from "./uid-lookup";

import {
  buildDirectSearch,
  parseDirectSearch
} from "../../server/response-preview/direct-source.cjs";

const run = promisify(execFile);

const DIRECT_READER = "import ast, base64, json, os, re, ssl, sys, signal\nfrom pathlib import Path\nfrom urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler, ProxyHandler\n\nclass NoRedirect(HTTPRedirectHandler):\n\n    def redirect_request(self, *args, **kwargs):\n        raise ValueError('redirect_denied')\ntry:\n    signal.alarm(14)\n    refs = json.loads(base64.b64decode(sys.argv[1], validate=True))\n    if not isinstance(refs, list) or not 1 <= len(refs) <= 100:\n        raise ValueError()\n    for ref in refs:\n        if set(ref) != {'uid', 'index', 'id'} or not re.fullmatch('[0-9a-f]{64}', ref['uid']) or (not re.fullmatch('wazuh-alerts-4\\\\.x-\\\\d{4}\\\\.\\\\d{2}\\\\.\\\\d{2}', ref['index'])) or (not isinstance(ref['id'], str)) or (not 1 <= len(ref['id']) <= 512):\n            raise ValueError()\n    config = Path('/etc/filebeat/filebeat.yml').read_text()\n    match = re.search('(?m)^output\\\\.elasticsearch:\\\\s*$', config)\n    if not match:\n        raise ValueError()\n    fields = {}\n    for line in config[match.end():].splitlines():\n        if line.strip() and (not line[0].isspace()) and (not line.lstrip().startswith('#')):\n            break\n        m = re.match('^\\\\s+([\\\\w.-]+):\\\\s*(.*?)\\\\s*$', line)\n        if m:\n            fields[m.group(1)] = m.group(2)\n\n    def value(name):\n        raw = fields.get(name, '').strip()\n        if raw.startswith('['):\n            raw = ast.literal_eval(raw)[0]\n        raw = str(raw).strip('\\'\"')\n        m = re.fullmatch('\\\\$\\\\{([A-Za-z_]\\\\w*)(?::([^}]*))?\\\\}', raw)\n        return os.environ.get(m.group(1), m.group(2) or '') if m else raw\n    host = value('hosts').rstrip('/')\n    user = value('username')\n    password = value('password')\n    if not host.startswith('https://') or not user or (not password):\n        raise ValueError()\n    ctx = ssl.create_default_context(cafile=value('ssl.certificate_authorities') or None)\n    cert = value('ssl.certificate')\n    key = value('ssl.key')\n    if cert and key:\n        ctx.load_cert_chain(cert, key)\n    selected = ['manager.name', 'agent.id', 'id', 'timestamp', 'rule.id', 'rule.level', 'rule.description', 'rule.mitre', 'agent.name', 'agent.ip', 'data.srcip', 'data.srcuser', 'data.dstuser']\n    from datetime import datetime\n    plan = json.loads(base64.b64decode(sys.argv[2], validate=True))\n    if len(refs) != 1 or plan['event_uid'] != refs[0]['uid']:\n        raise ValueError('identity_scope')\n    approved = json.loads(\n        base64.b64decode(sys.argv[3], validate=True)\n    )\n    if (\n        not isinstance(approved, list)\n        or not 1 <= len(approved) <= 100\n        or not all(\n            isinstance(a, str)\n            and re.fullmatch('[0-9]{3,12}', a)\n            and a not in ('000', '006')\n            for a in approved\n        )\n        or len(set(approved)) != len(approved)\n        or plan['agent_id'] not in approved\n    ):\n        raise ValueError('agent_scope')\n    if not re.fullmatch('[0-9]{1,12}', plan['rule_id']):\n        raise ValueError('rule_scope')\n    start = datetime.strptime(plan['start'], '%Y-%m-%dT%H:%M:%S.%fZ')\n    end = datetime.strptime(plan['end'], '%Y-%m-%dT%H:%M:%S.%fZ')\n    if (end - start).total_seconds() != 600:\n        raise ValueError('time_scope')\n    indices = list(dict.fromkeys(('wazuh-alerts-4.x-' + d.strftime('%Y.%m.%d') for d in (start, end))))\n    if indices != plan['indices']:\n        raise ValueError('index_scope')\n    search_path = '/' + ','.join(indices) + '/_search'\n    body = {'size': 25, 'track_total_hits': True, '_source': ['manager.name', 'agent.id', 'agent.ip', 'id', 'rule.id', 'timestamp', 'data.srcip'], 'query': {'bool': {'filter': [{'term': {'agent.id': plan['agent_id']}}, {'term': {'rule.id': plan['rule_id']}}, {'range': {'timestamp': {'gte': plan['start'], 'lte': plan['end']}}}]}}}\n    auth = base64.b64encode((user + ':' + password).encode()).decode()\n    req = Request(host + search_path, data=json.dumps(body).encode(), headers={'Authorization': 'Basic ' + auth, 'Content-Type': 'application/json'}, method='POST')\n    with build_opener(ProxyHandler({}), HTTPSHandler(context=ctx), NoRedirect()).open(req, timeout=12) as response:\n        content = response.read(2 * 1024 * 1024 + 1)\n    if len(content) > 2 * 1024 * 1024:\n        raise ValueError()\n    print(json.dumps(json.loads(content), allow_nan=False))\nexcept Exception:\n    print('SOURCE_READ_UNAVAILABLE', file=sys.stderr)\n    sys.exit(1)";

export async function readDirectWazuhAlert(
  uid: string,
  identity: {
    event_uid: string;
    agent_id: string;
    rule_id: string;
    timestamp_utc: string;
  },
  approvedAgents: string[] = ["008"]
) {
  try {
    if (
      process.env.WAZUH_COMPOSE_PROJECT !== "wazuh" ||
      identity.event_uid !== uid ||
      !approvedAgents.includes(identity.agent_id) ||
      ["000", "006"].includes(identity.agent_id)
    ) {
      return { status: "unavailable" };
    }

    const plan = buildDirectSearch(identity, approvedAgents);

    const source = await resolveWazuhSource(
      "wazuh.manager"
    );

    if (
      source.project !== "wazuh" ||
      source.running !== true ||
      source.status !== "running"
    ) {
      return { status: "unavailable" };
    }

    const refs = Buffer.from(JSON.stringify([{
      uid,
      index: plan.indices[0],
      id: "scoped-read-only"
    }])).toString("base64");

    const request = Buffer.from(
      JSON.stringify(plan)
    ).toString("base64");

    const { stdout } = await run(
      "docker",
      [
        "exec", source.id,
        "python3", "-c",
        DIRECT_READER, refs, request,
        Buffer.from(
          JSON.stringify(approvedAgents)
        ).toString("base64")
      ],
      {
        timeout: 16000,
        maxBuffer: 2 * 1024 * 1024,
        encoding: "utf8"
      }
    );

    return parseDirectSearch(
      plan,
      JSON.parse(stdout),
      canonicalWazuhUid
    );

  } catch {
    return { status: "unavailable" };
  }
}
