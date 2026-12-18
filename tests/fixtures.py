import yaml

def scenario(root,name,opts,rounds=3):
    folder=root/name
    folder.mkdir()
    data=dict(rounds=rounds,actors=dict(a=dict(budget=3,send=1),b=dict(budget=0)),
              edges=[dict(source='a',target='b',detection=.6)],noise=[.7,.8,.9],
              controls=dict(verification=0,visibility=.9,audit=0),runtime=opts)
    (folder/'world.yaml').write_text(yaml.safe_dump(data),encoding='utf8')
    return folder


def pair(root,back=True,empty=False):
    link=dict(id='talk',target='child',enter={'inbox':{'from':'coins'}})
    if back:
        link['return']={} if empty else {'coins':{'from':'change','op':'add'}}
    a=scenario(root,'parent',dict(initial_state={'coins':4,'secret':12},exports=['coins'],
               imports={'coins':{'min':0,'max':8}},links=[link]))
    b=scenario(root,'child',dict(initial_state={'change':-2},exports=['change'],
               imports={'inbox':{'min':0,'max':8}}),2)
    return a,b
