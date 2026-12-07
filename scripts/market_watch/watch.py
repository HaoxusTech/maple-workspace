"""Worker-owned cron checks; configuration and receipts stay outside Git."""
import argparse
import datetime as dt
import fcntl
import json
import math
from pathlib import Path
import subprocess
import time
from zoneinfo import ZoneInfo

SOURCE = 'https://query1.finance.yahoo.com/v8/finance/chart/MSFT?interval=1d&range=1mo'
ZONE = ZoneInfo('America/New_York')
CRONTAB_LOCK = Path('/var/lock/maple-market-crontab.lock')


def above(price, threshold):
    if not all(math.isfinite(value) and value > 0 for value in (price, threshold)):
        raise ValueError('Invalid price or threshold')
    return price > threshold


def without_job(crontab, marker):
    if not marker.startswith('# maple-market-') or '\n' in marker:
        raise ValueError('Invalid dedicated cron marker')
    return ''.join(line for line in crontab.splitlines(keepends=True)
                   if not line.rstrip().endswith(marker))


def evaluate(payload, now, config):
    result = payload['chart']['result'][0]
    meta = result['meta']
    if meta['symbol'] != 'MSFT' or meta['currency'] != 'USD':
        raise ValueError('Unexpected symbol or currency')
    observed = dt.datetime.fromtimestamp(meta['regularMarketTime'], dt.timezone.utc)
    age = (now - observed).total_seconds()
    if age < -60 or age > config['max_age_seconds']:
        raise ValueError('Stale or future source observation')
    common = dict(symbol='MSFT', source=SOURCE, observation_time_utc=observed.isoformat(),
                  retrieved_at_utc=now.isoformat(), source_timezone='America/New_York')
    if config['mode'] == 'demo':
        price = float(meta['regularMarketPrice'])
        return [dict(common, demo=True, freshness='Source-reported price; not verified live',
                     condition='above (strict >)', observed_usd=price, threshold_usd=threshold,
                     matched=above(price, threshold)) for threshold in config['thresholds']]
    timestamps = result['timestamp']
    closes = result['indicators']['quote'][0]['close']
    if len(timestamps) != len(closes) or len(closes) < 2:
        raise ValueError('Incomplete daily bars')
    latest, previous = closes[-1], closes[-2]
    if latest is None or previous is None:
        raise ValueError('Unavailable closing bar')
    above(float(latest), float(previous))
    session = dt.datetime.fromtimestamp(timestamps[-1], ZONE).date()
    if session != now.astimezone(ZONE).date() or observed.astimezone(ZONE).date() != session:
        raise ValueError('Today close unavailable; holiday, delay or outage possible')
    if observed.astimezone(ZONE).hour < 16:
        raise ValueError('Cannot confirm completed regular session')
    change = 100 * (latest / previous - 1)
    return [dict(common, close_usd=latest, previous_close_usd=previous,
                 session_date=str(session), change_percent=change,
                 condition='change >= 5% or change <= -5%', matched=abs(change) >= 5)]


def phase(config, epoch):
    if epoch < config['start_epoch']:
        return 'wait'
    return 'expired' if epoch >= config['expiry_epoch'] else 'run'


def remove(config):
    with CRONTAB_LOCK.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = subprocess.run(['crontab', '-l'], capture_output=True, text=True, check=True)
        subprocess.run(['crontab', '-'], input=without_job(current.stdout, config['cron_marker']),
                       text=True, check=True)


def utc_now():
    return dt.datetime.now(dt.timezone.utc)


def emit(config, level, output):
    receipt = subprocess.run(['maple-event', '--origin', config['origin'], '--level', level,
                              '--context', 'MSFT watch: notify WARNING/ERROR; INFO nonmatches silent. No trading.'],
                             input=json.dumps(output), capture_output=True, text=True, timeout=45)
    print(json.dumps(dict(level=level, output=output, submission_exit=receipt.returncode,
                          receipt=receipt.stdout, diagnostics=receipt.stderr)), flush=True)
    if receipt.returncode:
        raise RuntimeError('Event submission unconfirmed; do not blindly retry')


def run(config, state):
    now = utc_now()
    demo = config['mode'] == 'demo'
    if demo:
        status = phase(config, time.time())
        if status == 'wait':
            return
        if status == 'expired' or (state / 'attempted').exists():
            remove(config)
            return
        (state / 'attempted').touch(exist_ok=False)
    elif now.astimezone(ZONE).weekday() > 4 or now.astimezone(ZONE).strftime('%H:%M') != '16:30':
        return
    try:
        response = subprocess.run(['maple-web', 'fetch', SOURCE], capture_output=True,
                                  text=True, timeout=60, check=True)
        retrieved_at = utc_now()
        results = evaluate(json.loads(response.stdout), retrieved_at, config)
        for output in results:
            emit(config, 'WARNING' if output['matched'] else 'INFO', output)
    except Exception as error:
        emit(config, 'ERROR', dict(source=SOURCE, attempt_time_utc=now.isoformat(),
                                  error=str(error), result='No confirmed completion'))
    finally:
        if demo:
            remove(config)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--state', type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    if config['mode'] not in ('close', 'demo'):
        raise ValueError('Unknown mode')
    if not 0 < config['max_age_seconds'] <= 4 * 86400:
        raise ValueError('Invalid freshness limit')
    if config['mode'] == 'demo':
        if not 0 < config['expiry_epoch'] - config['start_epoch'] <= 300:
            raise ValueError('Demo window must be at most five minutes')
        if len(config['thresholds']) != 2:
            raise ValueError('Demo requires two thresholds')
        without_job('', config['cron_marker'])
    args.state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (args.state / 'lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        run(config, args.state)


if __name__ == '__main__':
    main()
