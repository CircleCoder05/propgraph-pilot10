package imaging

import "testing"

func Test_R5_F1(t *testing.T) {
	check(t, Convolve3x3(strip(10, 20, 90), avg, &ConvolveOptions{OutsideZero: true, Border: "wrap", Normalize: true}), 10, 40, 37)
}
func Test_R5_F2(t *testing.T) {
	check(t, Convolve5x5(strip(10, 20), [25]float64{0: 1}, &ConvolveOptions{OutsideZero: true, Bias: 9}), 9, 9)
}
func Test_R5_X1(t *testing.T) {
	check(t, Convolve3x3(strip(10, 20, 90), avg, &ConvolveOptions{OutsideZero: true, LocalNormalize: true}), 15, 40, 55)
}
