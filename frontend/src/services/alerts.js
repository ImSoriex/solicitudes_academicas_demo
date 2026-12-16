import Swal from 'sweetalert2'

const confirmButtonColor = '#525358'
const destructiveButtonColor = '#dc2626'

export function showSuccessAlert(title, text) {
  return Swal.fire({
    confirmButtonColor,
    icon: 'success',
    text,
    title,
  })
}

export function showErrorAlert(title, text) {
  return Swal.fire({
    confirmButtonColor,
    icon: 'error',
    text,
    title,
  })
}

export function showConfirmAlert(title, text, confirmButtonText = 'Confirmar') {
  return Swal.fire({
    cancelButtonText: 'Cancelar',
    confirmButtonColor: destructiveButtonColor,
    confirmButtonText,
    focusCancel: true,
    icon: 'warning',
    showCancelButton: true,
    text,
    title,
  })
}

export function showTextInputConfirmAlert({
  confirmText = 'Confirmar',
  inputLabel,
  text,
  title,
  validationMessage = 'Completa este campo.',
}) {
  return Swal.fire({
    cancelButtonText: 'Cancelar',
    confirmButtonColor: destructiveButtonColor,
    confirmButtonText: confirmText,
    focusCancel: true,
    input: 'textarea',
    inputAttributes: {
      maxlength: '500',
    },
    inputLabel,
    inputValidator: (value) => (
      value?.trim().length >= 3 ? undefined : validationMessage
    ),
    showCancelButton: true,
    text,
    title,
  })
}
