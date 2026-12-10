"""Pure affiliate contracts. All money is integer minor units; rates are basis points."""
import re
from madar import core


def referral_code(code):
    if not isinstance(code,str) or not re.fullmatch(r'[0-9a-f]{32}',code):
        raise core.Problem(400,'invalid_affiliate_code')
    return code


def partner_policy(data):
    if (not isinstance(data,dict) or set(data)!={'status','rate_bps','expected_revision'} or
        data['status'] not in ('active','disabled') or type(data['rate_bps']) is not int or
        not 0<=data['rate_bps']<=10000 or (data['status']=='active' and data['rate_bps']==0) or
        type(data['expected_revision']) is not int or data['expected_revision']<1):
        raise core.Problem(400,'invalid_affiliate_policy')
    return dict(data)


def commission(*,rate_bps,delivered,returned,collected,refund_hold=False):
    if (any(type(x) is not int or x<0 for x in (rate_bps,delivered,returned,collected)) or
        rate_bps>10000 or returned>delivered):
        raise core.Problem(409,'affiliate_reconciliation_required')
    net=delivered-returned
    eligible=0 if refund_hold else min(net,collected)
    # Floor once per document, never per item; no float or cumulative rounding drift.
    return {'net_sales':net,'collected':collected,'eligible':eligible,
            'commission':eligible*rate_bps//10000,'refund_hold':bool(refund_hold)}
