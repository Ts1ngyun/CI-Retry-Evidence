import Std

namespace Crossing
abbrev Mask (n : Nat) := Fin n → Bool
structure Model (n b c : Nat) where
  batch : Fin n → Fin b
  cell : Fin n → Option (Fin c)
  budget : Fin b → Nat
  recovered : Fin c → Nat

variable {n b c : Nat}
def rows (n : Nat) := List.ofFn (fun i : Fin n => i)
def batchRows (m : Model n b c) (i : Fin b) := (rows n).filter (fun h => m.batch h == i)
def cellRows (m : Model n b c) (j : Fin c) := (rows n).filter (fun h => m.cell h == some j)
def valid (m : Model n b c) :=
  (∀ i, m.budget i ≤ (batchRows m i).length) ∧
  (∀ j, m.recovered j ≤ (cellRows m j).length)
def schedule (m : Model n b c) (a : Mask n) := ∀ i, (batchRows m i).countP a = m.budget i
def world (m : Model n b c) (z : Mask n) :=
  (∀ h, m.cell h = none → z h = false) ∧ (∀ j, (cellRows m j).countP z = m.recovered j)
def cap (k s : Nat) := 2 * min k (s-k)
-- Split each internal capacity p_ij into its actual unit edges. Bits select
-- those edges, and hence specify all source/cell and batch/sink flows.
def flow (m : Model n b c) (f : Mask n) :=
  (∀ h, m.cell h = none → f h = false) ∧
  (∀ j, (cellRows m j).countP f ≤ cap (m.recovered j) (cellRows m j).length) ∧
  (∀ i, (batchRows m i).countP f ≤ cap (m.budget i) (batchRows m i).length)
def bit (x : Bool) : Int := if x then 1 else 0
def term (a b z t : Bool) := (bit a - bit b) * (bit z - bit t)
def score (xs : List (Fin n)) (a b z t : Mask n) : Int :=
  (xs.map (fun h => term (a h) (b h) (z h) (t h))).sum
def pos (a b z t : Bool) : Bool := decide (0 < term a b z t)
def mark (a b z t : Mask n) : Mask n := fun h => pos (a h) (b h) (z h) (t h)

-- Both packing inequalities for equal-weight binary vectors, valid for every finite list.
theorem mismatchBounds {α : Type} (xs : List α) (a b : α → Bool) :
    xs.countP (fun h => a h != b h) ≤ xs.countP a + xs.countP b ∧
    xs.countP (fun h => a h != b h) + xs.countP a + xs.countP b ≤ 2 * xs.length := by
  induction xs with
  | nil => simp
  | cons x xs ih =>
    cases ha : a x <;> cases hb : b x <;> simp [List.countP_cons, ha, hb] <;> omega

theorem capBound {α : Type} (xs : List α) (a b : α → Bool) (k : Nat)
    (ha : xs.countP a = k) (hb : xs.countP b = k) :
    xs.countP (fun h => a h != b h) ≤ cap k xs.length := by
  have h := mismatchBounds xs a b
  unfold cap
  omega

theorem inspect (a b z t : Bool) :
    (pos a b z t = true → a != b) ∧ (pos a b z t = true → z != t) ∧
    term a b z t ≤ bit (pos a b z t) := by
  cases a <;> cases b <;> cases z <;> cases t <;> decide

theorem countMono {α : Type} (xs : List α) (p q : α → Bool)
    (h : ∀ x, p x = true → q x = true) : xs.countP p ≤ xs.countP q := by
  induction xs with
  | nil => simp
  | cons x xs ih =>
    have hx := h x
    cases hp : p x <;> cases hq : q x <;> simp [List.countP_cons, hp, hq] at * <;> omega

theorem upperFlow (m : Model n b c) (a b' z t : Mask n)
    (ha : schedule m a) (hb : schedule m b') (hz : world m z) (ht : world m t) :
    flow m (mark a b' z t) := by
  refine ⟨?_, ?_, ?_⟩
  · intro h hh
    simp [mark, pos, term, hz.1 h hh, ht.1 h hh]
  · intro j
    exact Nat.le_trans (countMono _ _ _ (fun x => (inspect (a x) (b' x) (z x) (t x)).2.1))
      (capBound _ _ _ _ (hz.2 j) (ht.2 j))
  · intro i
    exact Nat.le_trans (countMono _ _ _ (fun x => (inspect (a x) (b' x) (z x) (t x)).1))
      (capBound _ _ _ _ (ha i) (hb i))

theorem scoreBound (xs : List (Fin n)) (a b z t : Mask n) :
    score xs a b z t ≤ (xs.countP (mark a b z t) : Int) := by
  induction xs with
  | nil => simp [score]
  | cons x xs ih =>
    have hx := (inspect (a x) (b x) (z x) (t x)).2.2
    change term (a x) (b x) (z x) (t x) ≤ bit (mark a b z t x) at hx
    cases hp : mark a b z t x <;> simp [score, List.countP_cons, hp, bit] at * <;> omega

-- Maximum of the actual schedule/world objective and maximum integral flow
-- have a common attained value, over arbitrary sizes (including zero).
def CrossedDiameter : Prop := ∀ n b c (m : Model n b c), valid m →
  ∃ v : Nat,
    (∃ f, flow m f ∧ (rows n).countP f = v) ∧
    (∀ f, flow m f → (rows n).countP f ≤ v) ∧
    (∃ a b' z t, schedule m a ∧ schedule m b' ∧ world m z ∧ world m t ∧
      score (rows n) a b' z t = (v : Int)) ∧
    (∀ a b' z t, schedule m a → schedule m b' → world m z → world m t →
      score (rows n) a b' z t ≤ (v : Int))
#print axioms upperFlow
#print axioms scoreBound
theorem optimalFlow (m : Model n b c) :
    ∃ v : Nat, (∃ f, flow m f ∧ (rows n).countP f = v) ∧
    (∀ f, flow m f → (rows n).countP f ≤ v) := by
  classical
  let vals := (List.range (n+1)).filter
    (fun v => decide (∃ f, flow m f ∧ (rows n).countP f = v))
  let zero : Mask n := fun _ => false
  have zflow : flow m zero := by simp [flow, zero]
  have inVals (f : Mask n) (hf : flow m f) : (rows n).countP f ∈ vals := by
    apply List.mem_filter.mpr
    constructor
    · apply List.mem_range.mpr
      have bound := List.countP_le_length (l := rows n) (p := f)
      have hl : (rows n).length = n := by simp [rows]
      rw [hl] at bound
      omega
    · simpa using (show ∃ g, flow m g ∧ (rows n).countP g = (rows n).countP f from ⟨f, hf, rfl⟩)
  cases hv : vals.max? with
  | none =>
    have he := List.max?_eq_none_iff.mp hv
    have hz := inVals zero zflow
    simp [he] at hz
  | some v =>
    obtain ⟨vmem, vmax⟩ := List.max?_eq_some_iff'.mp hv
    exact ⟨v, of_decide_eq_true (List.mem_filter.mp vmem).2, fun f hf => vmax _ (inVals f hf)⟩
#print axioms optimalFlow
end Crossing
