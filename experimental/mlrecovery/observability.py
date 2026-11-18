"""Train/validation-only EDA of existing causal signal availability; no new features."""
from common import *
import polars as pl


def main():
    fields = {
        'prior_sender_inbound_24h': pl.col('Sender_HasPriorIn_86400s') >= .5,
        'prior_sender_outbound_24h': pl.col('Sender_HasPriorOut_86400s') >= .5,
        'prior_receiver_inbound_24h': pl.col('Receiver_HasPriorIn_86400s') >= .5,
        'prior_receiver_outbound_24h': pl.col('Receiver_HasPriorOut_86400s') >= .5,
        'sender_fanin3_24h': pl.col('Sender_FanIn3_86400s') >= .5,
        'sender_fanout3_24h': pl.col('Sender_FanOut3_86400s') >= .5,
        'prior_repeated_pair_24h': pl.col('PairPriorCount_86400s') > 0,
        'existing_rapid_forwarding_1h': pl.col('Sender_RapidForwarding_3600s') >= .5,
        'existing_rapid_forwarding_24h': pl.col('Sender_RapidForwarding_86400s') >= .5,
        'no_sender_inbound_in_payment_currency_24h': pl.col('Sender_NoInboundInCurrency_86400s') >= .5,
        'cross_currency_transfer': pl.col('PaymentCurrency') != pl.col('ReceivingCurrency'),
    }
    frame = (pl.scan_parquet(OLD / 'features.parquet').filter(pl.col('EventTimePosition') < B)
             .with_columns(pl.when(pl.col('EventTimePosition') < A).then(pl.lit('train'))
                           .otherwise(pl.lit('validation')).alias('split'),
                           pl.when(pl.col('PaymentFormat') == 'ACH').then(pl.lit('ACH'))
                           .otherwise(pl.lit('nonACH')).alias('format_group'))
             .group_by(['split', 'format_group', 'Is_Laundering'])
             .agg(pl.len().alias('rows'), *[expr.mean().alias(name) for name, expr in fields.items()])
             .sort(['split', 'format_group', 'Is_Laundering'])
             .collect(engine='streaming'))
    write('behaviour_observability.json', {
        'scope': 'descriptive training/validation EDA only; not an extra feature-selection/tuning stage',
        'historical_rows_used': False,
        'aggregation': 'Fraction of rows with each already-defined causal condition; no cross-currency amount sums',
        'causality_limit': 'Cached prior-state feature definitions inherited; binary activation is not proof of laundering',
        'groups': frame.to_dicts(),
    })
    print(frame)


if __name__ == '__main__':
    main()
