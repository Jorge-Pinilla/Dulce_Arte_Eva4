"""
Evidencia de la Actividad 4: demuestra el rate limit de API Gateway.

Envía muchas solicitudes en paralelo y cuenta cuántas respondieron 200 y cuántas
429 (Too Many Requests). Funciona en Windows, Linux o Mac (solo Python estándar).

    python scripts/prueba_rate_limit.py https://TU_ID.execute-api.us-east-1.amazonaws.com/api/health/
    python scripts/prueba_rate_limit.py <url> --total 60 --paralelo 20

Con throttling de 2 solicitudes/seg y ráfaga 5, deberían aparecer varias 429.
Compara con la URL directa de la EC2: ahí responde 403 (bloqueada por el
middleware, porque no trae el header secreto del Gateway).
"""
import argparse
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor


def pedir(url):
    inicio = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            codigo = r.status
    except urllib.error.HTTPError as e:
        codigo = e.code
    except Exception as e:  # noqa: BLE001
        codigo = f'error: {type(e).__name__}'
    return codigo, (time.perf_counter() - inicio) * 1000


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('url')
    parser.add_argument('--total', type=int, default=40)
    parser.add_argument('--paralelo', type=int, default=20)
    args = parser.parse_args()

    print(f'Enviando {args.total} solicitudes ({args.paralelo} en paralelo) a {args.url}\n')
    inicio = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.paralelo) as pool:
        resultados = list(pool.map(pedir, [args.url] * args.total))
    duracion = time.perf_counter() - inicio

    for i, (codigo, ms) in enumerate(resultados, 1):
        print(f'#{i:03d}  HTTP {codigo}  {ms:7.1f} ms')

    conteo = Counter(c for c, _ in resultados)
    print('\nResumen:', dict(conteo))
    print(f'Duración total: {duracion:.2f} s  ->  {args.total / duracion:.1f} solicitudes/seg')
    if conteo.get(429):
        print('OK: API Gateway aplicó throttling (HTTP 429 Too Many Requests).')
    else:
        print('No hubo 429: aumenta --total/--paralelo o revisa el throttling de la etapa/ruta.')


if __name__ == '__main__':
    main()
