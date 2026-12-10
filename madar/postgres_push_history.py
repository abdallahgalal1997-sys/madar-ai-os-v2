"""Non-operational, credential-free Push history for the migration pilot."""

from madar.postgres_migration import Table


TABLES = (
    Table('web_push_subscriptions', ('id','company','user_id','starts_after'), ('id',),
          integers=('starts_after',),
          source_columns=('id','company','user_id','session_hash','endpoint','p256dh','auth','starts_after')),
    Table('web_push_deliveries', ('subscription','event_id','attempts','retry_at','status'),
          ('subscription','event_id'), integers=('event_id','attempts','retry_at')),
    Table('web_push_tests', ('subscription','id','created','retry_at','attempts','status','shown_at'),
          ('subscription',), integers=('created','retry_at','attempts','shown_at'), nullable=('shown_at',),
          source_columns=('subscription','id','ack_token','created','retry_at','attempts','status','shown_at')),
    Table('web_push_worker', ('id','checked_at'), ('id',), integers=('id','checked_at'),
          source_columns=('id','key_hash','checked_at')),
)


def validate(db):
    if db.execute("""
        SELECT 1 FROM web_push_deliveries d
        JOIN web_push_subscriptions s ON s.id=d.subscription
        JOIN audit a ON a.id=d.event_id
        WHERE a.company IS NULL OR a.company<>s.company OR d.event_id<=s.starts_after
        LIMIT 1
    """).fetchone():
        raise ValueError('Push history has a delivery outside its subscription company or event range.')
