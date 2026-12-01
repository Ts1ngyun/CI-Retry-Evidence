import CrossingModel

namespace Crossing
namespace Bridge

variable {n b c : Nat}

theorem rowsNodup (s : Nat) : (rows s).Nodup := by
  apply List.pairwise_iff_getElem.mpr
  intro i j hi hj hij
  simp [rows, Fin.mk.injEq]
  omega

theorem countTake {α : Type} [DecidableEq α] (xs : List α) (k : Nat)
    (nd : xs.Nodup) (le : k ≤ xs.length) :
    xs.countP (fun x => decide (x ∈ xs.take k)) = k := by
  let a := xs.take k
  let d := xs.drop k
  have app : a ++ d = xs := List.take_append_drop k xs
  have separate : ∀ x ∈ a, ∀ y ∈ d, x ≠ y :=
    (List.pairwise_append.mp (app.symm ▸ nd : (a ++ d).Nodup)).2.2
  have ha : a.countP (fun x => decide (x ∈ a)) = a.length :=
    List.countP_eq_length.mpr (by simp)
  have hd : d.countP (fun x => decide (x ∈ a)) = 0 := by
    apply List.countP_eq_zero.mpr
    intro x hx
    simpa using (fun ha => separate x ha x hx rfl : x ∈ a → False)
  change xs.countP (fun x => decide (x ∈ a)) = k
  rw [← app, List.countP_append, ha, hd]
  exact Nat.add_zero _ ▸ List.length_take_of_le le

def bucket (m : Model n b c) (i : Fin b) (j : Fin c) :=
  (rows n).filter (fun h => m.batch h == i && m.cell h == some j)

def project (m : Model n b c) (f : Mask n) (i : Fin b) (j : Fin c) :=
  (bucket m i j).countP f

def lift (m : Model n b c) (F : Fin b → Fin c → Nat) : Mask n := fun h =>
  match m.cell h with
  | none => false
  | some j => decide (h ∈ (bucket m (m.batch h) j).take (F (m.batch h) j))

theorem projectLift (m : Model n b c) (F : Fin b → Fin c → Nat)
    (fits : ∀ i j, F i j ≤ (bucket m i j).length) (i : Fin b) (j : Fin c) :
    project m (lift m F) i j = F i j := by
  unfold project
  rw [List.countP_congr (q := fun h => decide (h ∈ (bucket m i j).take (F i j))) ?congr]
  · exact countTake _ _ (List.Pairwise.filter _ (rowsNodup _)) (fits i j)
  case congr =>
    intro h hh
    have hkey := (List.mem_filter.mp hh).2
    simp only [Bool.and_eq_true, beq_iff_eq] at hkey
    simp [lift, hkey.1, hkey.2]

def total {α : Type} (xs : List α) (f : α → Nat) := (xs.map f).sum

theorem totalCongr {α : Type} (xs : List α) {f g : α → Nat} (eqn : ∀ x, f x = g x) :
    total xs f = total xs g := by rw [funext eqn]

theorem totalAdd {α : Type} (xs : List α) (f g : α → Nat) :
    total xs (fun x => f x + g x) = total xs f + total xs g := by
  induction xs with
  | nil => rfl
  | cons a xs ih => simp [total] at *; omega

theorem totalUnit {α : Type} [DecidableEq α] (xs : List α) (a : α) (nd : xs.Nodup) :
    total xs (fun x => if a = x then 1 else 0) = if a ∈ xs then 1 else 0 := by
  induction xs with
  | nil => simp [total]
  | cons x xs ih =>
    rcases List.nodup_cons.mp nd with ⟨fresh, tail⟩
    specialize ih tail
    by_cases hx : a = x <;> simp_all [total]

theorem partition (xs : List α) (p : α → Bool) (key : α → Option (Fin d))
    (defined : ∀ x, p x = true → (key x).isSome = true) :
    total (rows d) (fun i => xs.countP (fun x => p x && key x == some i)) = xs.countP p := by
  induction xs with
  | nil =>
    induction rows d <;> simp_all [total]
  | cons x xs ih =>
    simp only [List.countP_cons]
    rw [totalAdd, ih]
    cases hp : p x with
    | false =>
      simp only [hp, Bool.false_and, Bool.false_eq_true, ↓reduceIte, Nat.add_zero]
      suffices total (rows d) (fun _ => 0) = 0 by omega
      induction rows d <;> simp_all [total]
    | true =>
      obtain ⟨i, hi⟩ := Option.isSome_iff_exists.mp (defined x hp)
      simp only [hp, hi, Bool.true_and, beq_iff_eq, Option.some.injEq, ↓reduceIte]
      rw [totalUnit _ _ (rowsNodup _)]
      simp [rows]

-- All terminal marginals are conventional sums of the integer intersection flows.
theorem batchMargin (m : Model n b c) (f : Mask n)
    (fixed : ∀ h, m.cell h = none → f h = false) (i : Fin b) :
    total (rows c) (project m f i) = (batchRows m i).countP f := by
  unfold batchRows
  rw [List.countP_filter]
  let p := fun h => f h && m.batch h == i
  have defined : ∀ h, p h = true → (m.cell h).isSome = true := by
    intro h hp
    cases hc : m.cell h <;> simp_all [p, fixed]
  rw [← partition (rows n) p m.cell defined]
  apply totalCongr
  intro j
  unfold project bucket
  rw [List.countP_filter]
  apply List.countP_congr
  intro h _
  simp [p, and_assoc]

theorem cellMargin (m : Model n b c) (f : Mask n) (j : Fin c) :
    total (rows b) (fun i => project m f i j) = (cellRows m j).countP f := by
  unfold cellRows
  rw [List.countP_filter]
  let p := fun h => f h && m.cell h == some j
  rw [← partition (rows n) p (fun h => some (m.batch h)) (by simp)]
  apply totalCongr
  intro i
  unfold project bucket
  rw [List.countP_filter]
  apply List.countP_congr
  intro h _
  simp [p, and_assoc, and_comm, and_left_comm]

theorem allMargin (m : Model n b c) (f : Mask n) :
    total (rows b) (fun i => (batchRows m i).countP f) = (rows n).countP f := by
  rw [← partition (rows n) f (fun h => some (m.batch h)) (by simp)]
  apply totalCongr
  intro i
  unfold batchRows
  rw [List.countP_filter]
  apply List.countP_congr
  simp

def network (m : Model n b c) (F : Fin b → Fin c → Nat) :=
  (∀ i j, F i j ≤ (bucket m i j).length) ∧
  (∀ j, total (rows b) (fun i => F i j) ≤ cap (m.recovered j) (cellRows m j).length) ∧
  (∀ i, total (rows c) (F i) ≤ cap (m.budget i) (batchRows m i).length)

def value (F : Fin b → Fin c → Nat) := total (rows b) (fun i => total (rows c) (F i))

theorem integralValues (m : Model n b c) (v : Nat) :
    (∃ f, flow m f ∧ (rows n).countP f = v) ↔
    (∃ F, network m F ∧ value F = v) := by
  constructor
  · rintro ⟨f, hf, hv⟩
    have marg := batchMargin m f hf.1
    refine ⟨project m f, ⟨fun _ _ => List.countP_le_length, ?_, ?_⟩, ?_⟩
    · intro j
      rw [cellMargin]
      exact hf.2.1 j
    · intro i
      rw [marg]
      exact hf.2.2 i
    · unfold value
      rw [totalCongr _ marg, allMargin, hv]
  · rintro ⟨F, hF, hv⟩
    let f := lift m F
    have project_eq : project m f = F := funext (fun i => funext (projectLift m F hF.1 i))
    have fixed : ∀ h, m.cell h = none → f h = false := by
      intro h hh
      simp [f, lift, hh]
    have marg := batchMargin m f fixed
    rw [project_eq] at marg
    refine ⟨f, ⟨fixed, ?_, ?_⟩, ?_⟩
    · intro j
      rw [← cellMargin, project_eq]
      exact hF.2.1 j
    · intro i
      rw [← marg]
      exact hF.2.2 i
    · rw [← allMargin m f, ← totalCongr _ marg]
      exact hv

#print axioms integralValues
end Bridge
end Crossing
