"""Read the compact panel. Write deterministic CSV effect tables."""
import csv
from pathlib import Path
import sys
import numpy as np
from scipy.stats import t
from sklearn.ensemble import RandomForestRegressor

actions=np.array([0,1,2,3,4,5,7,8,9,10,20,21,22,31])
labels=('base fixed flat layer delegate veto double shift dedup load expert audit blind '
        'noresponse noresponsecheck invade nolearn heal calm calmheal serial broadcast '
        'joint quiet trace fixedcalm fixedshock staticinvader notrace fixedtrace nosign '
        'parallel isolated noswap noshare nocopy noregion force dense local localiso '
        'flatsource onlyroute forcedlayer').split()
cpu_labels='base expert filter posterior independent assign direct matchpost open matchfilter staticrep'.split()

def rf(x,y,train):
    xx=x.copy()
    # Restrict topology to a public binary indicator for the training support.
    forests=[]
    for i in actions:
        model=RandomForestRegressor(n_estimators=128,min_samples_leaf=5,random_state=301)
        model.fit(xx[train],(y[:,i]-y[:,0])[train])
        forests.append(model.predict(xx))
    return actions[np.argmax(forests,axis=0)],actions[y[train][:,actions].mean(0).argmax()]

def summarize(data,folder):
    out=Path(folder)
    out.mkdir(exist_ok=True,parents=True)
    z=np.load(data)
    rows=[];cases=[];policies=[]
    for d,world in enumerate([1,2,5,6]):
        ids=np.arange(d,len(z['x']),4)
        residue=np.arange(len(ids))%8
        train=residue<5
        x=z['x'][ids].astype(float)
        base=z['net8'][ids]/(32768*204800.)
        selected,fixed=rf(x,base,train)
        cpu=z['cpu_net'][ids]
        counts=z['cpu_counts'][ids]
        for size in [8,32,128,512]:
            if f'net{size}' not in z:continue
            y=z[f'net{size}'][ids]/((32768 if size==8 else 65536)*204800.)
            m=dict(zip(z[f'keys{size}'],z[f'm{size}'][ids].T.astype(float)))
            for split,mask in [('ordinary',residue==5),('unseen',residue==6)]:
                def result(name,group,series):
                    a=np.asarray(series)[mask]
                    mu=a.mean()
                    half=t.ppf(.975,len(a)-1)*a.std(ddof=1)/np.sqrt(len(a))
                    rows.append([world,size,split,group,name,len(a)]+[
                        round(float(v),8) for v in [mu,mu-half,mu+half,
                            np.median(a),a.min(),a.max(),np.mean(a>0)]])
                for name,series in m.items():result(name,'observed',series)
                for j in range(y.shape[1]):
                    result(labels[j],'vs_base',y[:,j]-y[:,0])
                chosen=y[np.arange(len(ids)),selected]
                for j in sorted({0,1,2,8,9,10,22,fixed}):
                    result(labels[j],'rf_vs',chosen-y[:,j])
                result('trainfixed','rf_vs',chosen-y[:,fixed])
                result('oracle','rf_vs',chosen-y[:,actions].max(1))
                for i in np.where(mask)[0]:
                    policies.append([world,size,split,ids[i],fixed,selected[i],round(chosen[i],9),
                        round(y[i,fixed],9),round(y[i,0],9)])
                for name,series in {
                    'material':y[:,11]-y[:,24],
                    'tracealone':y[:,24]-y[:,12],
                    'direct':y[:,28]-y[:,12],
                    'deterrence':y[:,11]-y[:,28],
                    'auditresponse':(y[:,11]-y[:,12])-(y[:,14]-y[:,13]),
                    'trace_response':(y[:,24]-y[:,12])-(y[:,29]-y[:,13]),
                    'lied_response':(m['lie11']-m['lie12'])-(m['lie14']-m['lie13']),
                    'invader_learning':y[:,15]-y[:,27],
                    'share_learning':m['end15']-m['end27'],
                    'veto_accuracy':m['ok5']-m['ok0'],
                    'direct_accuracy':m['ok4']-m['ok0'],
                    'queue_effect':m['backlog0']-m['backlog18'],
                }.items():result(name,'mechanism',series)
                for epoch in ['shock','after','late']:
                    gap=m[epoch+'0']-m[epoch+'18']
                    heal=m[epoch+'17']-m[epoch+'19']
                    rigid=m[epoch+'26']-m[epoch+'25']
                    result(epoch,'recovery',gap)
                    result(epoch+'_heal','recovery',heal)
                    result(epoch+'_heal_did','recovery',heal-gap)
                    result(epoch+'_adaptive_did','recovery',gap-rigid)
                    if epoch=='late':
                        result('late_recovered','recovery',gap>=-.01)
                        result('late_heal_recovered','recovery',heal>=-.01)
                if size==8:
                    for j,name in enumerate(cpu_labels):
                        result(name,'cpu_vs_base',cpu[:,j]-cpu[:,0])
                        result(name,'terminal_deviation',counts[:,j,4])
                        result(name,'terminal_max_gain',counts[:,j,5])
                    for j in [0,10]:
                        for q in range(4):
                            result(cpu_labels[j]+str(q),'quarterly_changes',counts[:,j,q])
                    for k,v in {'shared_vs_independent':cpu[:,3]-cpu[:,4],
                                'shared_vs_filter':cpu[:,3]-cpu[:,2],
                                'team_constraint':cpu[:,7]-cpu[:,8],
                                'matching_gain':cpu[:,7]-cpu[:,3],
                                'matching_given_filter':cpu[:,9]-cpu[:,2]}.items():
                        result(k,'cpu_contrast',v)
                else:
                    for epoch in ['crisis','after','late','queue']:
                        key='remote_'+epoch
                        result(epoch,'local_spill',m[key+'39']-m[key+'18'])
                    for j in [32,33,34,35,36,37,41,42]:
                        result(labels[j],'connected_minus',y[:,0]-y[:,j])
            effects=[y[:,0]-y[:,1],y[:,5]-y[:,0],y[:,15]-y[:,0],
                     (m['late17']-m['late19'])-(m['late0']-m['late18'])]
            effect=effects[d]
            pool=np.where(residue==0)[0]
            for sign in [-1,1]:
                i=pool[(sign*effect[pool]).argmax()]
                cases.append([world,size,sign,ids[i],ids[i+7],
                     round(effect[i],9),round(effect[i+7],9),*x[i].astype(int)])
    for file,heading,table in [
        ('effects','world size split group contrast n mean low high median min max positive',rows),
        ('tails','world size sign discovery repeat initial replication '+ ' '.join('x'+str(i) for i in range(12)),cases),
        ('selectors','world size split id fixed chosen net fixednet basenet',policies)]:
        with (out/(file+'.csv')).open('w',newline='') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(heading.split())
            w.writerows(table)

if __name__=='__main__':summarize(*sys.argv[1:])
