import { afterEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { reactive } from 'vue'

vi.mock('frappe-ui', () => ({
	FormControl: {
		props: ['modelValue', 'type', 'placeholder'],
		template: '<input :type="type" :placeholder="placeholder" :value="modelValue" />',
	},
	Password: { template: '<input type="password" />' },
	Select: {
		props: ['modelValue', 'options'],
		emits: ['update:modelValue'],
		template: `<select :value="modelValue" @change="$emit('update:modelValue', $event.target.value)">
			<option v-for="option in options" :value="option.value" :disabled="option.disabled">{{ option.label }}</option>
		</select>`,
	},
}))
vi.mock('frappe-ui/experimental', () => ({
	InputLabel: { props: ['label'], template: '<label>{{ label }}</label>' },
	InputDescription: { props: ['description'], template: '<div>{{ description }}</div>' },
}))
vi.mock('@/components/Controls/Link.vue', () => ({ default: { template: '<div />' } }))
vi.mock('@/components/Controls/BooleanSwitch.vue', () => ({ default: { template: '<div />' } }))
vi.mock('@/components/Controls/ImageUploadField.vue', () => ({ default: { template: '<div />' } }))
vi.mock('@/components/Controls/CautionIcon.vue', () => ({ default: { template: '<div />' } }))
vi.mock('@/components/RichTextEditor.vue', () => ({ default: { template: '<div />' } }))
vi.mock('@/components/Layouts/settings/desktop/SettingsCodeField.vue', () => ({ default: { template: '<div />' } }))

import SettingsFields from '@/components/Layouts/settings/desktop/SettingsFields.vue'

enableAutoUnmount(afterEach)
afterEach(() => vi.unstubAllGlobals())

describe('v16 settings preserve Dutch labels and native stored values', () => {
	it('translates sections, placeholders and choices without mutating schemas or saved values', async () => {
		const messages: Record<string, string> = {
			'System Configuration': 'Systeeminstellingen',
			Email: 'E-mail',
			Notifications: 'Meldingen',
			'Type something': 'Typ iets',
		}
		const translate = (text: string) => messages[text] || text
		vi.stubGlobal('__', translate)
		const options = ['Email', { label: 'Notifications', value: 'In-app', disabled: true }]
		const sections = [{
			label: 'System Configuration',
			fields: [
				{ name: 'notification', label: 'Notifications', type: 'select', options },
				{ name: 'note', label: 'Email', type: 'text', placeholder: 'Type something' },
			],
		}]
		const data = reactive({ notification: 'In-app', note: '' })
		const wrapper = mount(SettingsFields, {
			props: { sections, data },
			global: { mocks: { __: translate } },
		})
		expect(wrapper.text()).toContain('Systeeminstellingen')
		expect(wrapper.get('input').attributes('placeholder')).toBe('Typ iets')
		expect(wrapper.findAll('option').map((option) => option.text())).toEqual(['E-mail', 'Meldingen'])
		expect(wrapper.findAll('option').map((option) => option.attributes('value'))).toEqual(['Email', 'In-app'])
		expect(wrapper.findAll('option')[1].attributes('disabled')).toBeDefined()
		expect(data.notification).toBe('In-app')
		await wrapper.get('select').setValue('Email')
		expect(data.notification).toBe('Email')
		expect(wrapper.emitted('commit')).toEqual([['now']])
		expect(options).toEqual(['Email', { label: 'Notifications', value: 'In-app', disabled: true }])
	})
})
