package imaging

import (
	"image"
	"testing"
)

func sensorView() *image.NRGBA {
	frame := image.NewNRGBA(image.Rect(-6, 2, 8, 12))
	view := frame.SubImage(image.Rect(-4, 4, 3, 10)).(*image.NRGBA)
	for row := 0; row < 6; row++ {
		for column := 0; column < 7; column++ {
			offset := row*view.Stride + column*4
			copy(view.Pix[offset:], []byte{byte(column), byte(row), byte(row*10 + column), 255})
		}
	}
	return view
}

func Test_R2_F1(t *testing.T) {
	check(t, Convolve3x3(strip(1, 2, 3, 4), left, &ConvolveOptions{StepX: 2, StepY: -1}), 1, 1, 1, 2)
	check(t, Convolve5x5(strip(1, 2, 3, 4, 5), [25]float64{14: 1}, &ConvolveOptions{StepX: 2}), 5, 5, 5, 5, 5)
}
func Test_R2_F2(t *testing.T) {
	view := sensorView()
	filtered := Convolve5x5(view, [25]float64{19: 1}, &ConvolveOptions{StepX: 2, StepY: 3})
	pixel := filtered.NRGBAAt(1, 1)
	if pixel.R != 5 || pixel.G != 4 || pixel.B != 45 || pixel.A != 255 {
		t.Fatal(pixel)
	}
	out := Convolve3x3(box(), [9]float64{7: 1}, &ConvolveOptions{StepY: 2})
	if out.Pix[0] != 40 || out.Pix[4] != 40 {
		t.Fatal(out.Pix)
	}
}
func Test_R2_X1(t *testing.T) {
	check(t, Convolve3x3(strip(2, 7, 9), left, &ConvolveOptions{StepX: 8, Border: "wrap"}), 7, 9, 2)
	check(t, Convolve3x3(strip(2, 7, 9), left, &ConvolveOptions{StepX: 5, Border: "mirror"}), 7, 2, 7)
}
