package imaging

import "testing"

func Test_R1_F1(t *testing.T) {
	src := strip(10, 20, 40)
	src.Pix[3] = 44
	out := Convolve3x3(src, left, &ConvolveOptions{Border: "wrap"})
	check(t, out, 40, 10, 20)
	if out.Pix[3] != 44 || src.Pix[0] != 10 {
		t.Fatal("alpha or alias")
	}
	check(t, Convolve3x3(src, left, nil), 10, 10, 20)
}
func Test_R1_F2(t *testing.T) {
	check(t, Convolve5x5(strip(5, 70), [25]float64{0: 1}, &ConvolveOptions{Border: "mirror"}), 5, 70)
	check(t, Convolve3x3(strip(2, 8, 7), right, &ConvolveOptions{Border: "mirror"}), 8, 7, 8)
}
func Test_R1_F3(t *testing.T) {
	out := Convolve3x3(box(), [9]float64{1: -2}, &ConvolveOptions{Border: "wrap", Abs: true, Bias: 3})
	if out.Pix[0] != 83 || out.Pix[4] != 23 {
		t.Fatal(out.Pix)
	}
	check(t, Convolve3x3(strip(3, 4), left, &ConvolveOptions{Border: "other"}), 3, 3)
}
