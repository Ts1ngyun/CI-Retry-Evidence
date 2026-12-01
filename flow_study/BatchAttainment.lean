import Std

namespace BatchAttainment

/-- Counts of +1, 0 and -1 positions in a schedule. -/
structure Selection where
  pos : Nat
  zero : Nat
  neg : Nat

def feasible (p z m k : Nat) (a : Selection) : Prop :=
  a.pos ≤ p ∧ a.zero ≤ z ∧ a.neg ≤ m ∧ a.pos + a.zero + a.neg = k

def score (a : Selection) : Int := (a.pos : Int) - (a.neg : Int)
def top (p z k : Nat) : Selection :=
  ⟨min p k, min z (k-p), k-(p+z)⟩
def bottom (m z k : Nat) : Selection :=
  ⟨k-(m+z), min z (k-m), min m k⟩

theorem extrema (p z m k : Nat) (hk : k ≤ p+z+m) :
    feasible p z m k (top p z k) ∧ feasible p z m k (bottom m z k) ∧
    ∀ a, feasible p z m k a →
      score (bottom m z k) ≤ score a ∧ score a ≤ score (top p z k) := by
  refine ⟨?_, ?_, ?_⟩
  · simp only [feasible, top]
    omega
  · simp only [feasible, bottom]
    omega
  · intro a ha
    simp only [feasible] at ha
    simp only [score, bottom, top]
    omega

/-- Exact diameter within a batch whose two color counts differ by at most one.
    Arbitrary sizes of the neutral part and extreme/empty budgets are covered. -/
theorem balancedDiameter (p z m k : Nat) (hk : k ≤ p+z+m)
    (hp : p ≤ m+1) (hm : m ≤ p+1) :
    ∃ a b, feasible p z m k a ∧ feasible p z m k b ∧
      score a - score b = (min (p+m) (2*min k (p+z+m-k)) : Nat) ∧
      ∀ x y, feasible p z m k x → feasible p z m k y →
        score x - score y ≤ score a - score b := by
  obtain ⟨ht, hb, bounds⟩ := extrema p z m k hk
  refine ⟨top p z k, bottom m z k, ht, hb, ?_, ?_⟩
  · simp only [score, top, bottom]
    omega
  · intro x y hx hy
    have upper := (bounds x hx).2
    have lower := (bounds y hy).1
    omega

#print axioms balancedDiameter
end BatchAttainment
