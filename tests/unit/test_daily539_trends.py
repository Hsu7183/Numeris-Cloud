from datetime import date,timedelta
from scripts.daily539_trends import hit_rows,frequency_ranking


def fixtures():
    draws=[{'draw_no':str(i),'draw_date':(date(2026,10,1)+timedelta(days=i)).isoformat(),
            'numbers':[1,2,3,4,5]} for i in range(55)]
    sources={row['draw_date']:{'frequency':list(range(39,0,-1)),
                               'counts':list(range(1,40)), 'source_pdf':'original.pdf'}
             for row in draws}
    return draws,sources


def test_latest_bottom_30_rows_and_position_occurrence_counts():
    draws,sources=fixtures()
    table=hit_rows(draws,sources,'frequency')
    assert len(table['rows'])==30
    assert table['rows'][0]['date']==draws[-30]['draw_date']
    assert table['rows'][-1]['date']==draws[-1]['draw_date']
    assert table['rows'][0]['positions']==[35,36,37,38,39]
    assert table['rows'][0]['cells'][-5:]==[1]*5
    assert table['rows'][-1]['cells'][-5:]==[30]*5
    assert sum(table['totals'])==150
    shifted=hit_rows(draws[1:],sources,'counts')
    assert shifted['rows'][0]['cells'][:5]==[1]*5
    assert shifted['rows'][-1]['cells'][:5]==[30]*5


def test_missing_count_original_remains_blank_and_does_not_increment():
    draws,sources=fixtures()
    del sources[draws[-2]['draw_date']]
    table=hit_rows(draws,sources,'counts')
    assert table['verified_rows']==29
    assert table['missing_rows']==[draws[-1]['draw_date']]
    assert table['rows'][-1]['cells']==[0]*39
    assert sum(table['totals'])==145


def test_frequency_fallback_never_uses_the_target_draw():
    draws,_=fixtures()
    table=hit_rows(draws,{},'frequency')
    before=frequency_ranking(draws[:-1])
    expected=sorted(before.index(n)+1 for n in draws[-1]['numbers'])
    assert table['rows'][-1]['positions']==expected
    assert table['rows'][-1]['source_cutoff']==draws[-2]['draw_date']
