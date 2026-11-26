"""Verify the running lab through its real HTTPS endpoint and Docker metadata."""

import collections
import datetime
import json
from pathlib import Path
import re
import socket
import ssl
import subprocess
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
RESULT_PATH = ROOT / 'evidence' / 'verification.json'


def docker(*args, include_stderr=False):
    result = subprocess.run(
        ['docker', *args], cwd=ROOT, capture_output=True, text=True,
        encoding='utf-8', errors='replace', timeout=30,
    )
    if result.returncode:
        raise RuntimeError(f"docker {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout + result.stderr if include_stderr else result.stdout


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    result = {'checked_at': datetime.datetime.now().astimezone().isoformat(),
              'url': 'https://localhost/', 'passed': False}
    try:
        docker('compose', 'config', '--quiet')
        result['compose_config_valid'] = True
        result['nginx_config_check'] = docker(
            'compose', 'exec', '-T', 'nginx', 'nginx', '-t', include_stderr=True,
        ).strip()

        services = {}
        for service in ('app1', 'app2', 'nginx'):
            container_id = docker('compose', 'ps', '-q', service).strip()
            require(bool(container_id), f'{service} container is missing')
            metadata = json.loads(docker('inspect', container_id))[0]
            state = metadata['State']
            require(state['Running'], f'{service} is not running')
            require(state.get('Health', {}).get('Status') == 'healthy', f'{service} is not healthy')
            services[service] = {
                'container': metadata['Name'].lstrip('/'),
                'running': state['Running'], 'health': state['Health']['Status'],
                'user': metadata['Config']['User'],
                'published_ports': metadata['NetworkSettings']['Ports'],
            }
            if service in ('app1', 'app2'):
                mounts = [m for m in metadata['Mounts'] if m['Destination'] == '/storage']
                require(len(mounts) == 1 and mounts[0]['RW'] is False,
                        f'{service} /storage must be mounted read-only')
                require(metadata['Config']['User'] == 'www:www', f'{service} must use www:www')
                require(not any(metadata['NetworkSettings']['Ports'].values()),
                        f'{service} must not publish a host port')
                services[service]['storage_read_only'] = True
        result['services'] = services

        # Trust this lab's actual self-signed public certificate only for this
        # verifier; retain hostname verification and leave system trust unchanged.
        certificate = docker('compose', 'exec', '-T', 'nginx', 'cat', '/etc/nginx/certs/localhost.crt')
        context = ssl.create_default_context(cadata=certificate)
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context),
        )

        def request(path):
            req = urllib.request.Request('https://localhost' + path,
                                         headers={'Connection': 'close', 'Cache-Control': 'no-cache'})
            with opener.open(req, timeout=5) as response:
                return response.status, response.read().decode('utf-8'), dict(response.headers)

        with socket.create_connection(('127.0.0.1', 443), timeout=5) as tcp:
            with context.wrap_socket(tcp, server_hostname='localhost') as tls:
                peer = tls.getpeercert()
                result['tls'] = {
                    'version': tls.version(), 'hostname_verified': True,
                    'subject_alt_name': peer.get('subjectAltName'),
                    'not_before': peer.get('notBefore'), 'not_after': peer.get('notAfter'),
                }

        sequence = []
        for number in range(1, 21):
            status, body, headers = request('/')
            require(status == 200, f'Request {number}: HTTP {status}')
            match = re.search(r'<h1>Hello World from (app[12])!</h1>', body)
            require(match is not None, f'Request {number}: unexpected HTML')
            require(headers.get('Cache-Control') == 'no-store', 'Missing no-store response header')
            sequence.append(match.group(1))
            print(f'{number:02d}: HTTP {status}, {match.group(1)}')
        require(set(sequence) == {'app1', 'app2'}, 'Both backends must answer')
        require(all(a != b for a, b in zip(sequence, sequence[1:])), 'Sequential requests did not alternate')
        result['root_requests'] = {
            'count': len(sequence), 'sequence': sequence,
            'counts': dict(collections.Counter(sequence)), 'all_status_200': True,
            'strictly_alternating': True,
        }

        # Auxiliary browser/probe requests must not consume backend turns.
        previous = sequence[-1]
        auxiliary = []
        for _ in range(4):
            icon_status, _, _ = request('/favicon.ico')
            health_status, health_body, _ = request('/healthz')
            require(icon_status == 204, 'favicon must return 204')
            require(health_status == 200 and health_body == 'ok\n', 'healthz must return ok')
            status, body, _ = request('/')
            source = re.search(r'Hello World from (app[12])!', body).group(1)
            require(source != previous, 'An auxiliary endpoint advanced the backend rotation')
            auxiliary.append(source)
            previous = source
        result['auxiliary_requests'] = {'favicon_status': 204, 'health_status': 200,
                                        'root_sequence': auxiliary, 'rotation_preserved': True}
        alias_status, alias_body, _ = request('/hello')
        require(alias_status == 200 and re.search(r'Hello World from app[12]!', alias_body),
                '/hello alias must remain available')
        result['hello_alias_status'] = alias_status
        result['passed'] = True
        print('PASS: containers healthy, TLS verified, read-only mounts, round robin and auxiliary endpoints.')
    except Exception as error:
        result['error'] = str(error)
        raise
    finally:
        RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
        RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print('Evidence:', RESULT_PATH)


if __name__ == '__main__':
    main()
