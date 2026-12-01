"""Exact information diameter for two crossing partitions. Standard integral max-flow."""
from collections import defaultdict, deque
from numbers import Integral


def capacity_model(sizes, budgets, positions, counts):
    """Validate integer instance data and return the two terminal-capacity maps."""
    if set(sizes) != set(budgets):
        raise ValueError("batch sizes and budgets must use identical keys")
    for mapping in (sizes, budgets, positions, counts):
        if any(isinstance(v,bool) or not isinstance(v,Integral) or v<0 for v in mapping.values()):
            raise ValueError("all sizes, budgets, intersections and recovery counts must be nonnegative integers")
    # Normalize fixed-width Integral scalars before doing arithmetic.
    sizes = {i: int(n) for i, n in sizes.items()}
    budgets = {i: int(k) for i, k in budgets.items()}
    counts = {j: int(r) for j, r in counts.items()}
    population = defaultdict(int)
    by_batch = defaultdict(int)
    for (i,j), n in positions.items():
        if i not in sizes or j not in counts:
            raise ValueError("intersection must reference a declared batch and reporting cell")
        n = int(n)
        population[j] += n
        by_batch[i] += n
    if any(by_batch[i]>n or budgets[i]>n for i,n in sizes.items()):
        raise ValueError("free rows and budget must each fit within the batch")
    if any(r>population[j] for j,r in counts.items()):
        raise ValueError("recovery count exceeds the cell's free rows")
    left = {j:2*min(r,population[j]-r) for j,r in counts.items()}
    right = {i:2*min(budgets[i],n-budgets[i]) for i,n in sizes.items()}
    return left,right


def diameter(sizes,budgets,positions,counts,return_flow=False):
    left,right=capacity_model(sizes,budgets,positions,counts)
    residual=defaultdict(dict)
    source=("source",); sink=("sink",)
    def edge(a,b,c):
        if c:
            residual[a][b]=int(c)
            residual[b][a]=0
    for j,c in left.items():edge(source,("cell",j),c)
    for (i,j),c in positions.items():
        if left[j] and right[i]:edge(("cell",j),("batch",i),c)
    for i,c in right.items():edge(("batch",i),sink,c)
    value=0
    while True:
        prior={source:None}
        q=deque([source])
        while q and sink not in prior:
            u=q.popleft()
            for v,c in residual[u].items():
                if c and v not in prior:
                    prior[v]=u
                    q.append(v)
                    if v==sink:break
        if sink not in prior:break
        u=sink; path=[]
        while u!=source:
            path.append((prior[u],u));u=prior[u]
        step=min(residual[u][v] for u,v in path)
        for u,v in path:
            residual[u][v]-=step;residual[v][u]+=step
        value+=step
    if not return_flow:return value
    flow={(i,j):residual[("batch",i)].get(("cell",j),0) for i,j in positions}
    return value,flow


def witness(batch,cell,budgets,counts):
    """Return two genuine assignments and two schedules attaining the computed width.
    cell=None denotes a fixed row, excluded from possible recoveries."""
    if len(batch) != len(cell):
        raise ValueError("batch and cell vectors must contain the same candidate rows")
    rows=defaultdict(list);by_batch=defaultdict(list);by_cell=defaultdict(list)
    for index,(i,j) in enumerate(zip(batch,cell)):
        by_batch[i].append(index)
        if j is not None:
            rows[i,j].append(index);by_cell[j].append(index)
    sizes={i:len(indices) for i,indices in by_batch.items()}
    # A declared empty scheduling batch is feasible exactly at zero budget.
    for i in budgets:
        sizes.setdefault(i,0)
    p={pair:len(indices) for pair,indices in rows.items()}
    value,flow=diameter(sizes,budgets,p,counts,True)
    left,_=capacity_model(sizes,budgets,p,counts)
    selected={index for pair,indices in rows.items() for index in indices[:flow[pair]]}
    padded_odd=0
    for j,indices in by_cell.items():
        picked=sum(index in selected for index in indices)
        padded_odd+=picked%2
        need=left[j]-picked
        selected.update([index for index in indices if index not in selected][:need])
    # Each selected real edge represents one candidate. Attach one virtual cell edge
    # to each odd-degree batch, then alternate colors around even Euler circuits.
    adjacency=defaultdict(list)
    ends={}
    def add(e,u,v):
        ends[e]=(u,v)
        adjacency[u].append(e);adjacency[v].append(e)
    for e in selected:add(e,("b",batch[e]),("c",cell[e]))
    for i in by_batch:
        if len(adjacency["b",i])%2:add(("dummy",i),("b",i),("virtual",))
    used=set();sign={}
    for start in list(adjacency):
        stack=[(start,None)];circuit=[]
        while stack:
            u,incoming=stack[-1]
            while adjacency[u] and adjacency[u][-1] in used:adjacency[u].pop()
            if not adjacency[u]:
                stack.pop()
                if incoming is not None:circuit.append(incoming)
            else:
                e=adjacency[u].pop()
                a,b=ends[e]
                used.add(e)
                stack.append((b if u==a else a,e))
        assert len(circuit)%2==0
        for pos,e in enumerate(circuit):
            if isinstance(e,int):sign[e]=1 if pos%2 else -1
    first={e for e,s in sign.items() if s==1};second=selected-first
    for j,indices in by_cell.items():
        pos=sum(e in first for e in indices)
        neg=sum(e in second for e in indices)
        assert pos==neg==left[j]//2
        common=[e for e in indices if e not in selected][:int(counts[j])-pos]
        first.update(common);second.update(common)
    a=set();b=set()
    for i,indices in by_batch.items():
        best=sorted(indices,key=lambda e:sign.get(e,0),reverse=True)
        k=int(budgets[i])
        a.update(best[:k]);b.update(best[len(best)-k:])
    achieved=len(a&first)-len(b&first)-len(a&second)+len(b&second)
    assert achieved==value
    return value,a,b,first,second,padded_odd
