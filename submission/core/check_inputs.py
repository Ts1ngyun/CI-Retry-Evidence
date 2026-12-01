from crossed import diameter,witness

def rejects(fn,*args):
    try: fn(*args)
    except ValueError: return
    raise AssertionError('accepted invalid input')

rejects(diameter,{0:1},{0:1,1:1},{(0,0):1},{0:1})
rejects(diameter,{0:1},{0:1},{(0,0):1},{0:.5})
rejects(diameter,{0:1},{0:True},{},{})
rejects(diameter,{0:1},{0:1},{(1,0):1},{0:1})
rejects(diameter,{0:1},{0:1},{(0,1):1},{0:1})
rejects(witness,[0],[None],{0:0,1:1},{})
assert witness([0],[None],{0:0,1:0},{})[0]==0
assert diameter({0:0},{0:0},{},{0:0})==0
print('Integral domains, orphan keys, empty batches and infeasible counts checked.')

# NumPy scalars satisfy numbers.Integral but overflow during intermediate sums.
try:
    from numpy import int8
except ImportError:
    print('NumPy unavailable; skipped the fixed-width scalar regression.')
else:
    sizes = {i: int8(100) for i in range(2)}
    budgets = {i: int8(50) for i in sizes}
    positions = {(i,i): n for i,n in sizes.items()}
    value, flow = diameter(sizes,budgets,positions,budgets,return_flow=True)
    assert type(value) is int and value == 200 and flow == {(0,0):100,(1,1):100}
    rows = [0]*100+[1]*100
    assert witness(rows,rows,budgets,budgets)[0] == 200
    # Two narrow intersection counts also sum to 200 in one reporting cell.
    assert diameter(sizes,budgets,{(i,0):n for i,n in sizes.items()},{0:int8(100)}) == 200
    rejects(diameter,{0:int8(100)},{0:50},{(0,0):int8(80),(0,1):int8(80)},{0:40,1:40})
    print('NumPy int8 validation, flow and witness checked at diameter 200.')
