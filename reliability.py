"""Persisted recovery decisions; never infer completion from a delivery receipt."""
import hashlib
import time

OWNER_KINDS = {'email_verification', 'payment_setup', 'refund_decision'}


def block(task, notes, kind='technical'):
    if kind not in OWNER_KINDS | {'technical'}:
        raise ValueError('Unknown blocker category')
    previous = task.get('resume_status') if task['status'] in ('blocked_technical','waiting_for_user') else task['status']
    task.update(resume_status=previous, status='waiting_for_user' if kind in OWNER_KINDS else 'blocked_technical', blocker=notes, blocker_kind=kind)
    task.pop('next_check_at', None)
    task.setdefault('remaining_work_seconds',max(0,task['deadline']-time.time()))
    if kind not in OWNER_KINDS:
        signature = hashlib.sha256(notes.encode()).hexdigest()
        task.setdefault('recovery', {'signature': signature, 'attempts': 0, 'first_at': time.time()})
        task['operator_attention'] = False


def recover(task, receipt_state):
    if task['status'] != 'blocked_technical':
        raise ValueError('Only technical blockers may recover automatically')
    recovery = task.setdefault('recovery', {'attempts': 0, 'first_at': time.time()})
    if receipt_state not in ('settled', 'not_admitted'):
        task['operator_attention'] = True
        return False
    if recovery['attempts'] >= 2 or time.time() - recovery['first_at'] >= 600:
        task['operator_attention'] = True
        return False
    recovery['attempts'] += 1
    task['last_intervention'] = 'Diagnose this technical failure using fresh observations; reconcile website operations before any mutation: ' + task['blocker']
    task.update(status=task.pop('resume_status', 'building'), blocker='', blocker_kind=None, dispatch_epoch=task.get('dispatch_epoch', 0) + 1)
    task['deadline']=time.time()+task.pop('remaining_work_seconds',max(0,task['deadline']-time.time()))
    task.pop('web_attempt_counts', None)
    return True


def stage_role(task):
    phase = task.get('resume_status', 'building') if task['status'] == 'blocked_technical' else task['status']
    return 'argus' if phase == 'qa' or task.get('product_review_pending') else 'director' if phase == 'planning' else 'forge'


def dispatch_key(task):
    phase = task.get('resume_status', 'building') if task['status'] == 'blocked_technical' else task['status']
    if task.get('product_review_pending'):
        phase = 'product_qa'
    return f"{task['id']}:{task['revision']}:{phase}:{task['corrections']}:{task.get('dispatch_epoch', 0)}"
