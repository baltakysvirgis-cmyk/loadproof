// Tiny simavr host: loads an ELF for atmega328p, prints every byte the firmware writes to UART0. Used by test_avr.sh.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <simavr/sim_avr.h>
#include <simavr/sim_elf.h>
#include <simavr/avr_uart.h>
static void on_byte(struct avr_irq_t *irq, uint32_t value, void *param) { (void)irq; (void)param; putchar((int)value); }
int main(int argc, char **argv) {
  elf_firmware_t f = {{0}};
  if (argc < 2 || elf_read_firmware(argv[1], &f)) { fprintf(stderr, "cannot read elf\n"); return 2; }
  strcpy(f.mmcu, "atmega328p"); f.frequency = 16000000;
  avr_t *avr = avr_make_mcu_by_name(f.mmcu);
  if (!avr) return 2;
  avr_init(avr); avr_load_firmware(avr, &f);
  avr_irq_register_notify(avr_io_getirq(avr, AVR_IOCTL_UART_GETIRQ('0'), UART_IRQ_OUTPUT), on_byte, NULL);
  int st;
  for (long i = 0; i < 400000000L && (st = avr_run(avr)) != cpu_Done && st != cpu_Crashed; i++) {}
  fflush(stdout);
  return 0;
}
