import itertools,json,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'r8'/'teams'))
from audit import sdk
a,b,c=np.array(list(itertools.product(range(2),repeat=3))).T[:,:,None]
print(json.dumps(sdk((1,), (np.zeros(8),a,b,c,a^b^c),lambda x:x[...,0],full=True)))
