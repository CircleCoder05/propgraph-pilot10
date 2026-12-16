package imaging

import "testing"

func Test_R3_F1(t *testing.T) {
	view := sensorView()
	view.Pix[3*view.Stride+4*4+3] = 39
	view.Pix[view.Stride+3] = 40
	result := Convolve5x5(view, [25]float64{5: -2, 19: 1}, &ConvolveOptions{MinAlpha: 40, Abs: true, Bias: 3})
	pixel := result.NRGBAAt(2, 2)
	if pixel.R != 3 || pixel.G != 5 || pixel.B != 23 || pixel.A != 255 {
		t.Fatal(pixel)
	}
	src := strip(10, 40, 90)
	src.Pix[7] = 80
	check(t, Convolve3x3(src, avg, &ConvolveOptions{MinAlpha: 81, Normalize: true}), 7, 33, 60)
	check(t, Convolve3x3(src, avg, &ConvolveOptions{MinAlpha: 80, Normalize: true}), 20, 47, 73)
}
func Test_R3_F2(t *testing.T) {
	src := strip(3, 4)
	src.Pix[3] = 0
	out := Convolve3x3(src, left, &ConvolveOptions{MinAlpha: 1, Bias: 40})
	check(t, out, 3, 4)
	if out.Pix[3] != 0 {
		t.Fatal("alpha")
	}
	check(t, Convolve3x3(src, left, nil), 3, 3)
}
func Test_R3_X1(t *testing.T) {
	src := strip(12, 50, 90)
	src.Pix[7] = 0
	check(t, Convolve3x3(src, right, &ConvolveOptions{StepX: 2, MinAlpha: 1}), 90, 90, 90)
}
