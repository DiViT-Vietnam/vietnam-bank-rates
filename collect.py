import concurrent.futures, datetime, json, pathlib
import urllib.request, urllib.parse, math

TZ = datetime.timezone(datetime.timedelta(hours=7))
CURRENCIES = {'USD', 'EUR', 'RUB'}

def rows(items, code, cash, transfer, sell):
    def n(v):
        try:
            x = float(str(v).replace(',', '').strip())
            return x if math.isfinite(x) and x > 0 else None
        except (ValueError, TypeError):
            return None
    return [
        dict(
            currency=x[code],
            cash=n(x.get(cash)),
            transfer=n(x.get(transfer)),
            sell=n(x.get(sell))
        )
        for x in items if x.get(code) in CURRENCIES
    ]

def load(url, data=None, headers=None):
    candidates = [url]

    if 'vrbank.com.vn' in url:
        candidates = [url.split('?')[0], url]

    elif 'bidv.com.vn' in url:
        candidates = [
            'https://www.bidv.com.vn/ServicesBIDV/ExchangeRateServlet',
            url
        ]

    last_error = None

    for endpoint in dict.fromkeys(candidates):
        try:
            req = urllib.request.Request(
                endpoint,
                data=data,
                headers=headers or {}
            )

            with urllib.request.urlopen(req, timeout=35) as response:
                result = json.load(response)
                print('HTTP 200:', endpoint)
                return result

        except Exception as e:
            last_error = e
            print('FAILED:', endpoint, str(e))

    raise last_error

def vrb():
    date = datetime.datetime.now(TZ).strftime('%d/%m/%Y')

    j = load(
        'https://www.vrbank.com.vn/api/v1/exchange-rate?date='
        + urllib.parse.quote(date, safe=''),
        headers={'Accept-Language': 'vi'}
    )

    if j.get('success') is not True:
        raise ValueError('Unexpected response')

    x = j['data']['data']

    return x['date_update'], x['time_update'], rows(
        x['attached'],
        'CurrencyCode',
        'Buy',
        'Transfer',
        'Sell'
    )

def vcb():
    x = load(
        'https://www.vietcombank.com.vn/api/exchangerates?date='
    )

    return x['UpdatedDate'], '', rows(
        x['Data'],
        'currencyCode',
        'cash',
        'transfer',
        'sell'
    )

def bidv():
    x = load(
        'https://bidv.com.vn/ServicesBIDV/ExchangeRateServlet',
        data=b'',
        headers={
            'Content-Type': 'application/x-www-form-urlencoded'
        }
    )

    return x['day'], x['hour'], rows(
        x['data'],
        'currency',
        'mua_tm_value',
        'mua_ck_value',
        'ban_value'
    )

def run(pair):
    bank, fn = pair

    try:
        date, time, r = fn()
        today = datetime.datetime.now(TZ).date()

        if '/' in date:
            day = datetime.datetime.strptime(
                date, '%d/%m/%Y'
            ).date()
        else:
            day = datetime.date.fromisoformat(date[:10])

        if day != today:
            raise ValueError(
                'Quotation not dated today: ' + date
            )

        if not r or not any(
            x['cash'] or x['transfer'] or x['sell']
            for x in r
        ):
            raise ValueError('No rates')

        return dict(
            bank=bank,
            ok=True,
            date=date,
            time=time,
            rows=r
        )

    except Exception as e:
        return dict(
            bank=bank,
            ok=False,
            error=str(e)[:200]
        )

if __name__ == '__main__':
    with concurrent.futures.ThreadPoolExecutor(
        max_workers=3
    ) as ex:
        result = list(ex.map(run, [
            ('VRB', vrb),
            ('Vietcombank', vcb),
            ('BIDV', bidv)
        ]))

    snapshot = dict(
        fetchedAt=datetime.datetime.now(
            datetime.timezone.utc
        ).isoformat(),
        result=result
    )

    pathlib.Path('rates.json').write_text(
        json.dumps(
            snapshot,
            ensure_ascii=False,
            indent=2
        ) + '\n',
        encoding='utf-8'
    )

    print(json.dumps(snapshot, ensure_ascii=False))
