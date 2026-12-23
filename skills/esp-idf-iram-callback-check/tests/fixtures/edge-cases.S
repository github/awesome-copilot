/* Linked for inspection only. Never execute these exception instructions. */
.section .iram1,"ax"
.macro start name
    .align 4
    .global \name
    .type \name,@function
\name:
    entry a1, 32
.endm
.macro finish name
    retw.n
    .size \name, .-\name
.endm

start trap_syscall
    syscall
finish trap_syscall
start trap_ill
    ill
finish trap_ill
start trap_ill_n
    ill.n
finish trap_ill_n

/* Objdump encounters undecodable bytes after the first direct call. */
start partial
    call8 helper
    .word 0x12345678
    call8 no_size
finish partial

start mixed
    call8 helper
    call8 no_size
finish mixed
start only_zero
    call8 no_size
finish only_zero
/* Deliberately omit .size on this callee. */
start no_size
    retw.n

/* A label exactly at the exclusive end is outside the output section. */
start call_end
    call8 end_label
finish call_end
    .align 4
    .global end_label
    .type end_label,@function
end_label:

#ifdef LARGE
.section .text.large,"ax"
start unrelated
    retw.n
    .space 100000 - (. - unrelated)
    .size unrelated, .-unrelated
#endif
