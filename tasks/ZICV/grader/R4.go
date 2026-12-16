package imaging

import "testing"

func Test_R4_F1(t *testing.T) {
	check(t, Convolve3x3(strip(10, 20, 90), avg, &ConvolveOptions{LocalNormalize: true}), 13, 40, 67)
}
func Test_R4_F2(t *testing.T) {
	check(t, Convolve3x3(strip(10, 20, 90), [9]float64{3: 2, 5: -2}, &ConvolveOptions{LocalNormalize: true, Abs: true, Bias: 2}), 12, 82, 72)
}
func Test_R4_X1(t *testing.T) {
	src := strip(10, 40, 90)
	src.Pix[7] = 0
	check(t, Convolve3x3(src, avg, &ConvolveOptions{LocalNormalize: true, Normalize: true, MinAlpha: 1}), 10, 50, 90)
}
