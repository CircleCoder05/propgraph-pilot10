package imaging

import "testing"

func Test_R6_F1(t *testing.T) {
	src := strip(10, 20, 90)
	area := src.Bounds()
	area.Min.X++
	area.Max.X += 8
	out := Convolve3x3(src, left, &ConvolveOptions{Region: &area})
	check(t, out, 10, 20)
	out.Pix[0] = 0
	if src.Pix[0] != 10 || area.Max.X != 20 {
		t.Fatal("alias")
	}
}
func Test_R6_F2(t *testing.T) {
	src := strip(2, 3)
	area := box().Bounds()
	out := Convolve5x5(src, [25]float64{12: 1}, &ConvolveOptions{Region: &area})
	if !out.Bounds().Empty() {
		t.Fatal(out.Bounds())
	}
}
func Test_R6_X1(t *testing.T) {
	src := strip(8, 12, 40, 90, 120)
	area := src.Bounds()
	area.Min.X++
	area.Max.X -= 2
	check(t, Convolve3x3(src, left, &ConvolveOptions{Region: &area, Border: "wrap", StepX: 2}), 120, 8)
}
