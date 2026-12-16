import unittest
from dataclasses import replace
from billing_entitlement_v2 import decide, DAY, READ_VERSION
from billing_attempt_store_v1 import Reservation
from billing_plan_catalog_v1 import load_catalog, select_attempt
from test_billing_plan_catalog_v1 import A, B, U, ENV, price, items, session

START = 1797206400
ACCOUNT = 'acct_fixture'


def fixture(code='weekly', *, renewal=False, duration=None):
    a = select_attempt(load_catalog(ENV), code, A, U)
    amount = a.configured.plan.amount_minor
    days = duration if duration is not None else (7 if code == 'weekly' else 30)
    start = START + (days*DAY if renewal else 0)
    end = start+days*DAY
    inv = 'in_renewal' if renewal else 'in_fixture'
    pi = 'pi_renewal' if renewal else 'pi_fixture'
    ch = 'ch_renewal' if renewal else 'ch_fixture'
    def obj(kind, ident, **kw):
        return dict(object=kind, id=ident, livemode=False, **kw)
    return dict(reservation=Reservation(a, START-60, 'cs_test_fixture','cus_fixture','sub_fixture'),
                principal_hmac=A, configured_account=ACCOUNT, verified_account=ACCOUNT,
                test_enabled=True, tester_allowed=True, api_version=READ_VERSION,
                read_started=start+100, now=start+101,
                session={**session(a), 'object':'checkout.session','status':'complete','payment_status':'paid','customer':'cus_fixture','subscription':'sub_fixture'},
                checkout_items=items(a),
                subscription=obj('subscription','sub_fixture',customer='cus_fixture',currency='usd',status='active',collection_method='charge_automatically',
                    current_period_start=start,current_period_end=end,latest_invoice=inv,cancel_at=None,cancel_at_period_end=False,
                    items=dict(has_more=False,data=[dict(id='si_fixture',subscription='sub_fixture',quantity=1,price=price(a.configured))])),
                invoice=obj('invoice',inv,customer='cus_fixture',subscription='sub_fixture',paid=True,status='paid',paid_out_of_band=False,
                    collection_method='charge_automatically',billing_reason='subscription_cycle' if renewal else 'subscription_create',currency='usd',
                    amount_paid=amount,amount_due=amount,total=amount,subtotal=amount,amount_remaining=0,
                    post_payment_credit_notes_amount=0,pre_payment_credit_notes_amount=0,total_tax_amounts=[],total_discount_amounts=[],
                    payment_intent=pi,charge=ch,lines=dict(has_more=False,data=[dict(type='subscription',subscription_item='si_fixture',
                    proration=False,currency='usd',price={'id':a.configured.price_id},quantity=1,amount=amount,period=dict(start=start,end=end))])),
                payment_intent=obj('payment_intent',pi,customer='cus_fixture',latest_charge=ch,status='succeeded',currency='usd',amount_received=amount),
                charge=obj('charge',ch,customer='cus_fixture',payment_intent=pi,invoice=inv,currency='usd',status='succeeded',paid=True,captured=True,
                           refunded=False,disputed=False,amount_refunded=0,amount=amount,amount_captured=amount,payment_method_details={'type':'card'}))


class EntitlementTests(unittest.TestCase):
    def deny(self, f, reason=None):
        d = decide(**f)
        self.assertFalse(d.allowed, d)
        self.assertIsNone(d.expires_at)
        if reason: self.assertEqual(d.reason, reason)

    def test_initial_both_plans(self):
        for code in ('weekly','monthly'):
            f=fixture(code); d=decide(**f)
            self.assertTrue(d.allowed,d); self.assertEqual(d.plan_code,code)
            self.assertEqual(d.paid_through, f['subscription']['current_period_end'])
            self.assertEqual(d.expires_at,f['read_started']+300)

    def test_renewals_both_plans(self):
        for code in ('weekly','monthly'):
            f=fixture(code,renewal=True); d=decide(**f)
            self.assertTrue(d.allowed,d); self.assertEqual(d.invoice_id,'in_renewal')

    def test_month_lengths_and_week_exact(self):
        for days in (28,29,30,31): self.assertTrue(decide(**fixture('monthly',duration=days)).allowed)
        for code,days in (('weekly',6),('weekly',8),('monthly',27),('monthly',32)):
            self.deny(fixture(code,duration=days),'unsupported_period')

    def test_expiry_boundary_and_short_ttl(self):
        f=fixture(); end=f['subscription']['current_period_end']; f.update(read_started=end-1,now=end-1)
        self.assertEqual(decide(**f).expires_at,end)
        f['now']=end; self.deny(f,'outside_paid_period')

    def test_not_started(self):
        f=fixture(); f.update(read_started=START-1,now=START-1); self.deny(f,'outside_paid_period')

    def test_cancel_at_period_end_retains_paid_time(self):
        f=fixture(); f['subscription'].update(cancel_at_period_end=True,cancel_at=f['subscription']['current_period_end'])
        self.assertTrue(decide(**f).allowed)
        f['subscription']['status']='canceled'; self.deny(f,'subscription_not_active')

    def test_early_cancellation_unsupported(self):
        f=fixture(); f['subscription']['cancel_at']=f['now']+60; self.deny(f,'unsupported_cancel_date')

    def test_inactive_no_grace(self):
        for status in ('past_due','unpaid','incomplete','incomplete_expired','trialing','paused','canceled',None):
            with self.subTest(status=status):
                f=fixture(); f['subscription']['status']=status; self.deny(f,'subscription_not_active')

    def test_invoice_failed_even_if_active(self):
        for change in ({'paid':False},{'status':'open'},{'paid_out_of_band':True}):
            f=fixture(); f['invoice'].update(change); self.deny(f,'payment_not_confirmed')

    def test_refund_and_dispute(self):
        for change in ({'refunded':True},{'disputed':True},{'amount_refunded':1},{'amount_refunded':None},{'amount_refunded':False}):
            f=fixture(); f['charge'].update(change); self.deny(f,'refund_or_dispute')

    def test_no_capture_or_failed_intent(self):
        for field in ('captured','paid'):
            f=fixture(); f['charge'][field]=False; self.deny(f,'payment_not_confirmed')
        f=fixture(); f['payment_intent']['status']='requires_payment_method'; self.deny(f,'payment_not_confirmed')

    def test_ownership_and_attempt(self):
        f=fixture(); f['principal_hmac']=B; self.deny(f,'account_mismatch')
        for k,v in (('customer','cus_other'),('subscription','sub_other'),('client_reference_id','other')):
            f=fixture(); f['session'][k]=v; self.deny(f,'checkout_mismatch')
        f=fixture(); f['reservation']=replace(f['reservation'],subscription_id=None); self.deny(f,'missing_binding')

    def test_live_and_wrong_object_or_account(self):
        for key in ('session','subscription','invoice','payment_intent','charge'):
            for change in ({'livemode':True},{'livemode':None},{'id':'wrong'},{'object':'wrong'}):
                f=fixture(); f[key].update(change); self.deny(f,'object_mismatch')
        f=fixture(); f['verified_account']='acct_other'; self.deny(f,'environment_mismatch')

    def test_flags_and_api_version(self):
        for flag in ('test_enabled','tester_allowed'):
            f=fixture(); f[flag]=1; self.deny(f,'test_disabled')
        f=fixture(); f['api_version']='2025-03-31.basil'; self.deny(f,'environment_mismatch')

    def test_freshness_and_timestamp_types(self):
        for delta in (-1,46,300):
            f=fixture(); f['now']=f['read_started']+delta; self.deny(f,'stale_evidence')
        for bad in (True, float('nan'), '123', None):
            f=fixture(); f['now']=bad; self.deny(f,'invalid_timestamp')

    def test_old_invoice_cannot_renew(self):
        f=fixture(renewal=True); f['invoice']=fixture()['invoice']; self.deny(f,'object_mismatch')
        f=fixture(renewal=True); f['invoice']['lines']['data'][0]['period']=fixture()['invoice']['lines']['data'][0]['period']; self.deny(f,'period_mismatch')

    def test_wrong_links(self):
        for key,field in [('invoice','subscription'),('payment_intent','latest_charge'),('charge','invoice'),('charge','payment_intent')]:
            f=fixture(); f[key][field]='wrong'; self.deny(f)

    def test_wrong_amounts_and_currency(self):
        for key,field in [('session','amount_total'),('invoice','amount_paid'),('payment_intent','amount_received'),('charge','amount_captured')]:
            for amount in (999,1499,599.0,True):
                f=fixture(); f[key][field]=amount; self.deny(f,'amount_mismatch')
        f=fixture(); f['invoice']['currency']='eur'; self.deny(f,'unsupported_invoice')

    def test_wrong_plan_or_multiple_items(self):
        f=fixture(); f['subscription']['items']['data'][0]['price']=price(fixture('monthly')['reservation'].attempt.configured); self.deny(f,'price_contract_mismatch')
        for obj in ('checkout_items','subscription','invoice'):
            f=fixture(); target=f[obj] if obj=='checkout_items' else f[obj]['items' if obj=='subscription' else 'lines']; target['data']*=2; self.deny(f,'unsupported_items')

    def test_tax_discounts_proration_and_credits(self):
        for change in ({'total_tax_amounts':[{'amount':1}]},{'total_discount_amounts':[{'amount':1}]},{'post_payment_credit_notes_amount':1}):
            f=fixture(); f['invoice'].update(change); self.deny(f)
        f=fixture(); f['invoice']['lines']['data'][0]['proration']=True; self.deny(f,'invoice_line_mismatch')

    def test_missing_tax_or_discount_evidence_denied(self):
        for field in ('total_tax_amounts','total_discount_amounts'):
            f=fixture(); del f['invoice'][field]; self.deny(f,'unsupported_invoice')

    def test_missing_or_malformed_objects(self):
        for key in ('session','subscription','invoice','payment_intent','charge','checkout_items'):
            f=fixture(); f[key]=None; self.deny(f)
        f=fixture(); f['charge']['payment_method_details']=[]; self.deny(f,'unsupported_payment_method')

    def test_no_reuse_of_positive_decision_on_failure(self):
        f=fixture(); self.assertTrue(decide(**f).allowed)
        f['charge']=None; self.deny(f)

if __name__=='__main__': unittest.main()
