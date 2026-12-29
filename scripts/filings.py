"""Publish a sampled EDGAR Form 4 disclosure screen. No trades or private filings."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
FEED = 'https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=4&owner=only&count=100&output=atom'
LINK = re.compile(r'https://www\.sec\.gov/Archives/edgar/data/\d{1,10}/(\d{18})/(\d{10}-\d{2}-\d{6})-index\.htm')
AGENT = 'Market Lab Public Disclosure Research / github.com/noahlindblade1/BOT'
UTC = timezone.utc
MAX_BYTES = 4_000_000


def utc(dt):
    return dt.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.utcoffset() is None:
        raise ValueError('A timezone offset is required.')
    return parsed


def xml(raw):
    if len(raw) > MAX_BYTES or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('Unexpected XML declaration or filing size.')
    obj = ET.fromstring(raw)
    for element in obj.iter():
        element.tag = element.tag.split('}')[-1]
    return obj


def field(obj, path):
    return (obj.findtext(path) or '').strip()


def yes(obj, path):
    return field(obj, path).lower() in ('1', 'true')


def entries(feed, cutoff=None):
    doc = xml(feed)
    if doc.tag != 'feed':
        raise ValueError('Unexpected EDGAR feed')
    stamp = timestamp(field(doc, 'updated'))
    if stamp > datetime.now(UTC) + timedelta(minutes=2):
        raise ValueError('Feed timestamp is in the future.')
    limit = stamp if cutoff is None else min(stamp, cutoff)
    found = {}
    for e in doc.findall('entry'):
        if not any(c.get('term') in {'4','4/A'} for c in e.findall('category')):
            continue
        link = e.find('link')
        url = link.get('href', '') if link is not None else ''
        match = LINK.fullmatch(url)
        if not match or match[1] != match[2].replace('-', ''):
            raise ValueError('Unrecognized SEC accession link')
        accession = match[2]
        accepted = timestamp(field(e, 'updated'))
        if accepted > limit:
            continue
        # The same filing often appears once per reporter and once per issuer.
        if accession not in found or field(e,'title').endswith('(Issuer)'):
            found[accession] = dict(url=url, accepted=accepted, accession=accession)
    if not found:
        raise ValueError('No eligible Form 4 accessions in this feed window.')
    return limit, found


def number(value):
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        return None
    if not parsed.is_finite() or parsed <= 0 or not -12 <= parsed.adjusted() <= 15:
        return None
    return parsed


def parse_line(t, index, common, accepted):
    code = field(t, 'transactionCoding/transactionCode')
    if code not in ('P','S') or yes(t, 'transactionCoding/equitySwapInvolved'):
        return None
    direction = field(t, 'transactionAmounts/transactionAcquiredDisposedCode/value')
    if direction != {'P':'A', 'S':'D'}[code]:
        return None
    pieces = number(field(t, 'transactionAmounts/transactionShares/value'))
    price = number(field(t, 'transactionAmounts/transactionPricePerShare/value'))
    if pieces is None or price is None or pieces*price >= Decimal('1e18'):
        return None
    try:
        day = date.fromisoformat(field(t, 'transactionDate/value'))
    except ValueError:
        return None
    if day > accepted.date():
        return None
    title = field(t, 'securityTitle/value')
    if not title or not common['ticker'] or common['ticker'].upper() in ('N/A','NONE','NA','-'):
        return None
    ownership = field(t, 'ownershipNature/directOrIndirectOwnership/value')
    amount = (pieces*price).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    if amount <= 0:
        return None
    return dict(**common, id=f"{common['accession']}:{index}", date=day.isoformat(),
                side='Buy' if code == 'P' else 'Sell', shares=float(pieces),
                price=float(price), amount=float(amount), security=title,
                ownership={'D':'Direct','I':'Indirect'}.get(ownership,'Unspecified'))


def parse_submission(ref, raw):
    """Require a matching accession, acceptance header and Form 4 document."""
    acc = ref['accession']
    if not re.search(rb'ACCESSION NUMBER:\s*'+acc.encode()+rb'\s', raw):
        raise ValueError('SEC accession mismatch for '+acc)
    header = re.search(rb'<ACCEPTANCE-DATETIME>(\d{14})', raw)
    accepted = ref['accepted']
    # The complete submission reports an Eastern wall clock. Its paired Atom
    # entry carries the explicit UTC offset, including daylight saving time.
    if (not header or accepted.utcoffset() not in (timedelta(hours=-4), timedelta(hours=-5))
            or header[1].decode() != accepted.strftime('%Y%m%d%H%M%S')):
        raise ValueError('SEC acceptance time mismatch for '+acc)
    match = re.search(rb'<ownershipDocument\b.*?</ownershipDocument>', raw, re.DOTALL)
    if not match:
        raise ValueError('No ownership document in '+acc)
    form = xml(match[0])
    kind = field(form, 'documentType')
    if kind not in ('4','4/A'):
        raise ValueError('Unexpected form type for '+acc)
    owners, roles = set(), []
    for owner in form.findall('reportingOwner'):
        owner_id = field(owner,'reportingOwnerId/rptOwnerCik')
        if not owner_id:
            raise ValueError('Missing reporter identifier')
        owners.add(owner_id.lstrip('0'))
        for k, label in [('isDirector','Director'),('isOfficer','Officer'),
                         ('isTenPercentOwner','10% owner'),('isOther','Other')]:
            if yes(owner, 'reportingOwnerRelationship/'+k) and label not in roles:
                roles.append(label)
    issuer = field(form, 'issuer/issuerCik').lstrip('0')
    period = field(form, 'periodOfReport')
    if not issuer or not period or not owners:
        raise ValueError('Missing issuer, period or reporter')
    common = dict(ticker=field(form,'issuer/issuerTradingSymbol'),
                  issuer=field(form,'issuer/issuerName'),role=' · '.join(roles) or 'Unspecified',
                  planned=yes(form,'aff10b5One'),amended=kind=='4/A',
                  accepted=utc(accepted),accession=acc,url=ref['url'])
    stocks = form.findall('nonDerivativeTable/nonDerivativeTransaction')
    total = len(stocks) + len(form.findall('derivativeTable/derivativeTransaction'))
    rows = [parse_line(t,i,common,accepted) for i,t in enumerate(stocks,1)]
    return dict(amended=kind=='4/A', total=total, rows=[r for r in rows if r],
                keys={(issuer,owner,period) for owner in owners})


def screen(cutoff, records):
    amended = set().union(*(s['keys'] for s in records if s['amended']))
    # An amendment can replace only part of a filing. Quarantine matching
    # reporters in the same issuer/period instead of summing both versions.
    rows = [row for s in records if not (s['keys'] & amended) for row in s['rows']]
    rows.sort(key=lambda x:(-x['amount'],x['ticker'],x['id']))
    stats = dict(filings=len(records), purchases=sum(r['side']=='Buy' for r in rows),
                 sales=sum(r['side']=='Sell' for r in rows),
                 excluded=sum(s['total'] for s in records)-len(rows),
                 amendments=sum(s['amended'] for s in records))
    return dict(asOf=utc(cutoff),source='SEC EDGAR Form 4',feed=FEED,
                scope='Latest 100 feed entries before deduplication. Priced non-derivative P and S transactions only.',
                stats=stats,rows=rows)


class PublicFeed:
    def __init__(self, agent):
        self.agent = agent
        self.lock = threading.Lock()
        self.next_request = 0
        self.failed = False

    def fetch(self, url):
        for attempt in range(3):
            with self.lock:
                if self.failed:
                    raise RuntimeError('SEC access paused. Keep the previous snapshot.')
                time.sleep(max(0, self.next_request - time.monotonic()))
                self.next_request = time.monotonic() + .55
            try:
                with urlopen(Request(url, headers={'User-Agent':self.agent}),timeout=30) as response:
                    raw = response.read(MAX_BYTES+1)
                    if len(raw) > MAX_BYTES:
                        raise ValueError('Unexpectedly large SEC response')
                    return raw
            except HTTPError as e:
                if e.code in {403,429}:
                    with self.lock:
                        self.failed = True
                    raise RuntimeError('SEC access limited. Wait before refreshing.') from e
                if e.code not in {500,502,503,504} or attempt==2:
                    raise
            except (TimeoutError, URLError):
                if attempt==2:
                    raise
            time.sleep(2**(attempt+1))


def collect(cache=None, cutoff=None):
    client=PublicFeed(os.environ.get('SEC_USER_AGENT',AGENT))
    feed=(cache/'feed.atom').read_bytes() if cache else client.fetch(FEED)
    as_of, refs = entries(feed, cutoff)
    def load(ref):
        raw = ((cache/(ref['accession']+'.txt')).read_bytes() if cache
               else client.fetch(ref['url'].replace('-index.htm','.txt')))
        return parse_submission(ref, raw)
    with ThreadPoolExecutor(max_workers=4) as pool:
        records=list(pool.map(load, refs.values()))
    return screen(as_of,records)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=ROOT/'docs/filings.json')
    parser.add_argument('--as-of',type=timestamp,help='ISO cutoff, requires a UTC offset')
    parser.add_argument('--source-dir',type=Path,help='Offline feed.atom and <accession>.txt files')
    args=parser.parse_args()
    report=collect(args.source_dir,args.as_of)
    body=json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n'
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=args.out.parent,delete=False) as stream:
        stream.write(body)
    try:
        os.replace(stream.name,args.out)
    finally:
        Path(stream.name).unlink(missing_ok=True)
    print(report['asOf'],report['stats'])


if __name__=='__main__':
    main()
